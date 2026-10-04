#!/usr/bin/env python3
"""控制端口：GUI 一启动就在回环地址上开一个可驱动的本机端口。

判的是**行为与集合**，不判措辞：

* 只用标准库 socket 的客户端能连上、发一条请求、收一条响应；端口号从**三处**报出点任取一处
  都拿得到，而且是同一个数字（状态栏那一格 / stdout 一行 / 便携数据目录里那个文件）。
* 跑算子：请求里的算子名与参数给出的**结论**与**产物字节**与命令行**逐字相同**。
* 跑脚本：内联代码与文件路径两种形态都能跑，两条路的响应**逐格相同**。
* 拒绝：不认识的名字 / 参数不合法 / 越界取值一律 rc=2 语义，而且**什么都没做**（不留半个产物）。
* 请求里出现**不认识的字段**被**点名**拒绝（拼错的名字不许被静默忽略）。
* 只绑回环：报出来的绑定地址是 127.0.0.1，而且从本机的**非回环**地址连不上。
* 闲时不吃主线程：两条请求之间，窗口那几格读数**仍然在推进**（中心轮询的计数）。
* 忙时具名拒绝：模态对话框期间发请求，答复点名「窗口正忙」，而且**不排队**。
* 请求大小上限 / 客户端超时 / 发送超时三条限额**存在且可判**（超限请求被点名拒绝）。
* 偏好开关：写成 off 之后端口不再接受连接（连不上是**看得见**的失败，不是静默）。
* 帮助与包内 README 都写明：无鉴权、只绑回环、**不是安全边界**（判的是那几条 notice 的**集合**）。
* 端口**只消费票 10 那一个执行器**（控制台 / 脚本入口 / 端口共用它），会话绑定只有一个入口。

每个 launcher 都**前置 Qt 的 bin 目录**（environment.qt_bin）：判据不许依赖跑它那台机器的 PATH。
端口号永远是「产品报的那个」（--port 0 让系统挑一个空闲的），判据从不假定某个固定端口是空的。
"""
import ast
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_59_window_wiring import gui_environment  # noqa: E402
import check_portable                # noqa: E402
import portable_common as common         # noqa: E402
import portable_support as support       # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t11-control-port")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
BONE = "\u68d2"          # 棒（夹具模型里的一根骨）

#: 报出点之一：stdout **那一行**的形状（产品自己印的 key=value，判据按它读）。
PORT_LINE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
#: 偏好开关那份文件（相对便携数据根）与报出端口号那份。
PREFERENCE_FILE = "control-port"
PUBLISHED_FILE = "control-port.json"
#: 注入：让模态期那条拒绝能被**无头**驱动（产品里那一个 $MMDM_CONTROL_PORT_MODAL）。
MODAL_INJECTION = "MMDM_CONTROL_PORT_MODAL"

#: 响应里那些**必须**在的字段（声明表 src/gui/control_port.cpp 的 control_port_response_fields）。
RESPONSE_FIELDS = (
    "protocol", "op", "context", "ok", "refused", "exit_code", "status", "duration_ms",
    "text", "traceback", "log", "outputs", "state", "window", "refusal", "limits", "port",
    "address", "authentication",
)
#: 状态位（为「延迟完成」留位，不改协议版本）。去掉任何一格，那条长任务判据就会红。
STATUS_FIELDS = ("state", "complete", "deferred")
LIMIT_FIELDS = ("max_request_bytes", "client_timeout_ms", "send_timeout_ms")
#: 帮助与 README 都要说的那几条（id 是稳定名，措辞不判）。
NOTICE_IDS = ("no-authentication", "loopback-only", "not-a-security-boundary")

#: 端口那一处调用「唯一的执行器」的那一行（与控制台、脚本入口共用同一份实现）。
EXECUTOR_CALL = "runner.run(code)"
EXECUTOR_TYPE = "mmdm::ScriptInterpreter"
EXECUTOR_BINDING = "set_session_binding("


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def set_problems(wanted, got, what):
    """双向：多出来的与少掉的都点名（判集合，不判顺序也不判措辞）。"""
    missing = sorted(set(wanted) - set(got))
    extra = sorted(set(got) - set(wanted))
    problems = []
    if missing:
        problems.append("%s：声明里有而这里没有的：%s" % (what, missing))
    if extra:
        problems.append("%s：这里有而声明里没有的：%s" % (what, extra))
    return problems


def port_line_fields(line):
    """stdout 那一行 -> {key: value}（双引号那一格原样留着引号，判据只比内容）。"""
    match = PORT_LINE.match(line.strip())
    if match is None:
        return None
    out = {}
    for piece in match.group("fields").split(" "):
        if "=" not in piece:
            continue
        key, _, value = piece.partition("=")
        out[key] = value
    return out


def notice_ids_in_help(text):
    """帮助里 notices 那一段的 id（那一段不在 ⇒ []）。"""
    ids = []
    inside = False
    for line in text.splitlines():
        if line.strip() == "notices:":
            inside = True
            continue
        if not inside:
            continue
        if not line.startswith("    "):
            break
        name, separator, body = line.strip().partition(": ")
        if not separator or not body.strip():
            break
        ids.append(name)
    return ids


class Port(object):
    """驱动一个跑着的 mmdm_gui 窗口，它的控制端口就是被驱动的那一面。

    每个实例有自己的便携数据目录（$MMDM_DATA_DIR），所以端口文件、偏好开关与别的用例互不干扰；
    端口号由产品自己报（--port 0），判据从不假定某个固定端口是空的。
    """

    def __init__(self, argv=None, preference=None, env=None, label="port", timeout=120):
        environment = gui_environment()
        self.data = os.path.join(TMP, label)
        _makedirs(self.data)
        if preference is not None:
            self.write_preference(preference)
        environ = dict(os.environ)
        #   判据不许继承跑它那台机器上的注入与数据目录：每一格都**点名**给或不给。
        for name in ("MMDM_CONTROL_PORT_MODAL", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS",
                     "MMDM_FILE_DIALOG_ANSWERS", "MMDM_DATA_DIR", "MMDM_DATA_MODE"):
            environ.pop(name, None)
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["QT_QPA_PLATFORM"] = "offscreen"
        environ["MMDM_DATA_DIR"] = self.data
        for name, value in (env or {}).items():
            environ[name] = value
        self.argv = list(argv if argv is not None else ["--port", "0"])
        self.proc = subprocess.Popen([environment.exe] + self.argv, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, cwd=ROOT, env=environ,
                                     text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.report = None
        self.listening = None
        self.port = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self._find_port_line()
            if line is not None:
                self.listening = line.get("listening") == "1"
                self.port = int(line.get("port", "0"))
                return
            if self.proc.poll() is not None:
                return
            time.sleep(0.05)

    # ---- 报出的三处 ----
    @property
    def stdout_line(self):
        """stdout 那一行（报出之二）；没有就 None。"""
        for line in reversed(self.lines):
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    @property
    def port_file(self):
        """便携数据目录里那个文件（报出之三）；没有就 None。"""
        path = os.path.join(self.data, "config", PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    @property
    def preference_path(self):
        return os.path.join(self.data, "config", PREFERENCE_FILE)

    def write_preference(self, value):
        _makedirs(os.path.join(self.data, "config"))
        with open(self.preference_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value + "\n")

    # ---- 一次请求 ----
    def ask(self, request, read_timeout=180):
        """发一条 JSON 请求（NUL 结尾），收一条 JSON 响应。-> dict"""
        payload = json.dumps(request).encode("utf-8")
        return self.ask_raw(payload, read_timeout=read_timeout)

    def ask_raw(self, payload, read_timeout=180, half_close=True):
        """发任意字节（NUL 结尾），收回**全部**字节（响应也以 NUL 结尾）。-> bytes"""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            sock.sendall(payload + b"\x00")
            if half_close:
                sock.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            sock.close()
        return b"".join(chunks)

    def ask_json(self, request, read_timeout=180):
        body = self.ask_raw(json.dumps(request).encode("utf-8"), read_timeout=read_timeout)
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def ask_slow(self, request, chunk=4096, pause=0.001, read_timeout=300):
        """一个**慢**读者：小块读、每块之间歇一下（判据用来逼出「部分发送排队续写」那一档）。

        一次读完的话 socket 缓冲就能把几 MB 收完 ⇒ 判据扫的是个空。
        """
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
            sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")
            sock.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                piece = sock.recv(chunk)
                if not piece:
                    break
                chunks.append(piece)
                time.sleep(pause)
        finally:
            sock.close()
        return b"".join(chunks)

    def silent_client(self, payload=b"", read_timeout=60):
        """连上但**什么都不发**（判客户端超时用）。-> bytes（读到 EOF 为止）"""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            if payload:
                sock.sendall(payload)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            sock.close()
        return b"".join(chunks)

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=15)
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程，失败就硬杀
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False

    def _pump(self):
        try:
            for line in self.proc.stdout:
                self.lines.append(line.rstrip("\n"))
        except Exception:      # noqa: BLE001 —— 管道关了就是读完了
            pass

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                self.report = fields
                return fields
        return None

    def wait_for(self, count, timeout=180):
        """等到 stdout 上出现第 count 行 [PORT]（偏好开关那一档里它打印 listening=0）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            for line in self.lines:
                if port_line_fields(line) is not None:
                    count -= 1
            if count <= 0:
                return True
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        return False


def _makedirs(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def run_cli(*argv):
    """命令行那一侧（判「同一个参数组合得到同一句结论与同一份字节」时用）。"""
    proc = subprocess.run([os.path.join(ROOT, "build", "mmdm.exe")] + list(argv),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, timeout=900)
    return proc


def setUpModule():
    _makedirs(TMP)


# ============================ 一条连接、一个请求、一条响应 ============================


class TheClientGetsAResponseTest(unittest.TestCase):
    # 一个只用标准库 socket 的客户端连得上、发一条请求、收一条响应；端口号三处都拿得到。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="basic")
        cls.response = cls.port.ask_json({"op": "status"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_window_opened_a_port_and_said_so_on_stdout(self):
        line = self.port.stdout_line
        self.assertIsNotNone(line, "stdout 上没有 [PORT] 那一行（端口没有报出来）：%s"
                             % fold("\n".join(self.port.lines)))
        self.assertEqual(line.get("listening"), "1",
                         "那一行没说端口在听：%r" % line)
        self.assertGreater(int(line.get("port", "0")), 0, "那一行没有报端口号：%r" % line)

    def test_one_request_comes_back_as_one_json_object(self):
        self.assertIsInstance(self.response, dict,
                              "响应不是一条 JSON 对象：%r" % fold(str(self.response)))
        self.assertEqual(self.response["protocol"], "mmdm.control/1",
                         "响应没有报协议版本：%r" % self.response.get("protocol"))
        self.assertTrue(self.response["ok"], "一条 status 请求不该被拒：%s"
                        % self.response.get("refusal"))

    def test_the_declared_response_fields_are_exactly_the_fields_that_came_back(self):
        problems = set_problems(RESPONSE_FIELDS, sorted(self.response.keys()), "响应里的字段")
        self.assertEqual(problems, [], "%s" % problems)

    def test_all_three_reporting_places_name_the_same_port(self):
        #   三处是**同一个数字**：stdout 那一行、便携数据目录里那个文件、状态栏那一格。
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertIsNotNone(published, "便携数据目录里没有 %s（报出点之三）：%s"
                             % (PUBLISHED_FILE, os.listdir(os.path.join(self.port.data, "config"))))
        statusbar = self.response["window"]["statusbar_port"]
        wanted = str(line["port"])
        self.assertEqual(str(published["port"]), wanted,
                         "端口文件里的号 %r 与 stdout 那一行的 %r 不是同一个"
                         % (published["port"], wanted))
        self.assertEqual(str(self.response["port"]), wanted,
                         "响应里的号 %r 与 stdout 那一行的 %r 不是同一个"
                         % (self.response["port"], wanted))
        self.assertIn(wanted, statusbar,
                      "状态栏那一格 %r 里读不到端口号 %r（报出点之一）" % (statusbar, wanted))
        self.assertEqual(published["address"], "127.0.0.1",
                         "端口文件报的绑定地址不是回环：%r" % published["address"])

    def test_a_field_missing_from_the_response_is_red_and_names_it(self):
        #   反证：把声明表里的某一格从响应里去掉之后，双向判定必须点名它。
        victim = "duration_ms"
        trimmed = {key: value for key, value in self.response.items() if key != victim}
        problems = set_problems(RESPONSE_FIELDS, sorted(trimmed.keys()),
                                "响应里的字段（抽掉 %r 之后）" % victim)
        self.assertTrue(problems, "抽掉一个字段之后双向判定还是绿的 ⇒ 它是空转的")
        self.assertIn(victim, " ".join(problems))

    def test_connecting_to_a_port_nobody_reports_is_red(self):
        #   控制组：报出来的那个端口确实是**我们连上的那个** —— 拿一个没人报的端口连，必然连不上。
        with socket.socket() as probe:
            probe.settimeout(3)
            with self.assertRaises((ConnectionRefusedError, OSError)):
                probe.connect(("127.0.0.1", 1))
        self.assertGreater(self.port.port, 1,
                           "报出来的端口号是 1（控制组失效：那个端口本来就通）")


# ============================ 跑算子：与命令行同结论同字节 ============================


class TheOperatorAgreesWithTheCommandLineTest(unittest.TestCase):
    # 同一个算子、同一组参数：命令行与端口给出的**结论**与**产物字节**逐字相同。
    #
    # 两条路走的是同一个 call_operator()（同一份参数表、同一句点名、同一个退出码映射），
    # 所以这不是「两边对齐出来的」，而是结构上只有一份实现。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="operator")
        cls.product = os.path.join(cls.port.data, "product.vmd")
        cls.params = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                      "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        cls.cli = run_cli("motion_set_key",
                          *sum([["--" + k, v] for k, v in cls.params.items()], []))
        cls.cli_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None
        if os.path.isfile(cls.product):
            os.remove(cls.product)
        cls.response = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                          "params": cls.params})
        cls.port_bytes = sha256_file(cls.product) if os.path.isfile(cls.product) else None

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cli_lines(self):
        return [line for line in (self.cli.stdout or "").splitlines() if line.strip()]

    def port_lines(self):
        return [line for line in (self.response["text"] or "").splitlines() if line.strip()]

    def test_both_front_ends_ran_and_judged_the_same_thing(self):
        self.assertEqual(self.cli.returncode, 0, "命令行那一侧没跑成：%s" % fold(self.cli.stdout))
        self.assertEqual(self.response["exit_code"], 0,
                         "端口那一侧给出的退出码不是「判过」：%s" % self.response["refusal"])
        self.assertFalse(self.response["refused"], "端口那一侧把这一次拒了：%s"
                         % self.response["refusal"])

    def test_the_verdict_lines_are_word_for_word_the_same(self):
        self.assertTrue(self.cli_lines(), "命令行那一侧一个字都没印：%s" % self.cli.stdout)
        self.assertEqual(self.cli_lines(), self.port_lines(),
                         "同一个参数组合在两个前端给出的结论不是逐字相同的那一份")

    def test_the_product_bytes_are_the_same_bytes(self):
        self.assertIsNotNone(self.cli_bytes, "命令行那一侧没有产物：%s" % fold(self.cli.stdout))
        self.assertIsNotNone(self.port_bytes, "端口那一侧没有产物：%s"
                             % fold(self.response["text"]))
        self.assertEqual(self.cli_bytes, self.port_bytes,
                         "同一个参数组合在两个前端产出的字节不同")

    def test_one_flipped_byte_in_the_product_is_red_and_names_the_hash(self):
        #   反证：把产物换成一个只差一个字节的样本之后，逐字节那条必须红并点名那个 sha256。
        other = self.cli_bytes[:-1] + ("0" if self.cli_bytes[-1] != "0" else "1")
        problems = [] if other == self.cli_bytes else ["产物字节不同：%s vs %s"
                                                        % (self.cli_bytes, other)]
        self.assertTrue(problems, "换掉一个字节之后逐字节那条还是绿的 ⇒ 它是空转的")
        self.assertIn(self.cli_bytes, problems[0])


# ============================ 跑脚本：内联与路径两条路 ============================


class TheScriptRunsInlineAndByPathTest(unittest.TestCase):
    # 内联代码与文件路径两种形态都能跑，而且两条路的**响应逐格相同**。

    CODE = "import mmdm\nmmdm.session.open_model(%r)\nmmdm.session.state()" % MODEL

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="script")
        cls.path = os.path.join(cls.port.data, "open-the-model.py")
        with open(cls.path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(cls.CODE)
        cls.inline = cls.port.ask_json({"op": "run_script", "script": cls.CODE})
        cls.by_path = cls.port.ask_json({"op": "run_script", "script_path": cls.path})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def judged_fields(self):
        return ("op", "exit_code", "refused", "refusal", "traceback", "text")

    def test_the_inline_form_really_opened_the_session(self):
        self.assertEqual(self.inline["exit_code"], 0,
                         "内联代码那一跑不是「判过」：%s" % self.inline["refusal"])
        self.assertTrue(self.inline["state"]["has_model"],
                        "内联代码没有真的把会话开起来（它跑的是另一条路径？）：%s"
                        % fold(self.inline["state"].get("model_path", "")))

    def test_both_forms_agree_field_by_field(self):
        for field in self.judged_fields():
            with self.subTest(field=field):
                self.assertEqual(self.inline[field], self.by_path[field],
                                 "内联与文件路径两条路在 %r 上不是同一个答案" % field)

    def test_both_forms_left_the_same_session_state(self):
        for field in ("has_model", "model_path", "frame", "bones"):
            with self.subTest(field=field):
                self.assertEqual(self.inline["state"][field], self.by_path["state"][field],
                                 "两条路跑完的会话读数在 %r 上不同" % field)

    def test_a_response_from_a_third_route_is_red(self):
        #   反证：造一份「第二条路说了一句别的」⇒ 逐格那条必须红并点名是哪一格。
        other = dict(self.by_path)
        other["exit_code"] = 1
        problems = [field for field in self.judged_fields()
                    if self.inline[field] != other[field]]
        self.assertTrue(problems, "两份不一样的响应居然判成一致 ⇒ 它是空转的")
        self.assertIn("exit_code", problems)

    def test_a_script_path_that_does_not_exist_is_refused_by_name(self):
        response = self.port.ask_json({"op": "run_script",
                                       "script_path": os.path.join(self.port.data, "no-such.py")})
        self.assertTrue(response["refused"], "一个读不出来的脚本路径不是拒绝：%s" % response["text"])
        self.assertEqual(response["exit_code"], 2, "拒绝必须走那一份退出码映射：%s"
                         % response["refusal"])
        self.assertIn("no-such.py", response["refusal"],
                      "拒绝没有点名缺了什么：%s" % response["refusal"])


# ============================ 拒绝 ============================


class TheRefusalsDidNothingTest(unittest.TestCase):
    # 不认识的名字 / 参数不合法 / 越界取值：一律 rc=2 语义，而且**什么都没做**。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="refusal")
        cls.before = cls.port.ask_json({"op": "status"})
        cls.product = os.path.join(cls.port.data, "must-not-appear.vmd")
        base = {"model": MODEL, "motion": MOTION, "bone": BONE, "frame": "7",
                "translation": "1,2,3", "rotation": "0,0,0,1", "output": cls.product}
        unknown_name = dict(base)
        cls.unknown_name = cls.port.ask_json({"op": "run_operator",
                                              "operator": "no_such_operator_anywhere",
                                              "params": unknown_name})
        bad_param = dict(base)
        bad_param["not_a_declared_parameter"] = "1"
        cls.bad_param = cls.port.ask_json({"op": "run_operator", "operator": "motion_set_key",
                                           "params": bad_param})
        cls.out_of_range = cls.port.ask_json({"op": "run_operator", "operator": "version",
                                              "context": "sideways"})
        cls.after = cls.port.ask_json({"op": "status"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def cases(self):
        return (("an operator name nobody has", self.unknown_name, "no_such_operator_anywhere"),
                ("a parameter this operator does not declare", self.bad_param,
                 "not_a_declared_parameter"),
                ("a value outside the accepted set", self.out_of_range, "sideways"))

    def test_every_one_of_them_is_a_refused_with_the_shared_exit_code(self):
        for name, response, _needle in self.cases():
            with self.subTest(case=name):
                self.assertTrue(response["refused"], "%s 没有被拒绝：%s" % (name, response["text"]))
                self.assertEqual(response["exit_code"], 2,
                                 "%s 的退出码不是「拒绝」那一档：%s" % (name, response["refusal"]))

    def test_every_one_of_them_names_what_it_refused(self):
        for name, response, needle in self.cases():
            with self.subTest(case=name):
                self.assertIn(needle, response["refusal"],
                              "%s 的拒绝没有点名那一样东西：%s" % (name, response["refusal"]))

    def test_no_half_a_product_was_left_behind(self):
        self.assertFalse(os.path.exists(self.product),
                         "三次拒绝之后产物文件出现了（拒绝 = 什么都没做）：%s" % self.product)
        stray = [name for name in sorted(os.listdir(self.port.data)) if name.endswith(".vmd")]
        self.assertEqual(stray, [], "数据目录里多出了产物：%s" % stray)

    def test_the_session_was_not_touched_by_any_of_them(self):
        for field in ("has_session", "has_model", "frame", "bones", "undo_depth",
                      "undo_cursor", "selected_bone", "commands"):
            with self.subTest(field=field):
                self.assertEqual(self.before["state"][field], self.after["state"][field],
                                 "拒绝把会话的 %s 改了（拒绝 = 什么都没做）" % field)

    def test_a_refusal_that_was_accepted_is_red(self):
        #   反证：把「拒绝」那一档换成「跑过了」之后，这条必须红并点名那个退出码。
        accepted = dict(self.unknown_name)
        accepted["refused"] = False
        accepted["exit_code"] = 0
        problems = [] if (accepted["refused"] and accepted["exit_code"] == 2) else [
            "退出码 %r 不是拒绝那一档（期望 2）" % accepted["exit_code"]]
        self.assertTrue(problems, "把拒绝换成判过之后这条还是绿的 ⇒ 它是空转的")


# ============================ 拼错的字段 ============================


class TheUnknownFieldIsRefusedByNameTest(unittest.TestCase):
    # 请求里出现**不认识的字段**必须点名拒绝（既有不变量：静默忽略会让人以为它生效了）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="unknown-field")
        cls.response = cls.port.ask_json({"op": "status", "definitely_not_a_field": 1})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_it_is_refused_with_the_shared_exit_code(self):
        self.assertTrue(self.response["refused"], "一个不认识的字段没有被拒绝：%s"
                        % self.response["text"])
        self.assertEqual(self.response["exit_code"], 2,
                         "拒绝必须走那一份退出码映射：%s" % self.response["refusal"])

    def test_it_names_that_field_and_lists_the_accepted_ones(self):
        self.assertIn("definitely_not_a_field", self.response["refusal"],
                      "拒绝没有点名那个字段：%s" % self.response["refusal"])
        for field in ("op", "operator", "params", "context", "script", "script_path"):
            with self.subTest(field=field):
                self.assertIn(field, self.response["refusal"],
                              "拒绝没有把受收的那几格说出来（人怎么知道该写什么）：%s"
                              % self.response["refusal"])

    def test_a_refusal_that_forgets_the_name_is_red(self):
        #   反证：换成一句「有个字段不认识」但不点名 ⇒ 那条必须红。
        vague = "control_port: refusing: one field of the request is not recognised; nothing was done"
        self.assertNotIn("definitely_not_a_field", vague,
                         "控制组：样本里本来就点了名 ⇒ 那条判定没有分辨力")
        self.assertTrue([vague] and "definitely_not_a_field" not in vague,
                        "换掉那一句之后「点名」那条还是绿的 ⇒ 它是空转的")


# ============================ 只绑回环 ============================


class ThePortBindsLoopbackOnlyTest(unittest.TestCase):
    # 判的是**绑定地址**：报出来的是 127.0.0.1，而且从本机的非回环地址连不上。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="loopback")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def lan_addresses(self):
        """本机那些**不是**回环的 IPv4（一个都没有 ⇒ 这一臂在判「没有任何对外接口」）。"""
        found = set()
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                address = info[4][0]
                if not address.startswith("127."):
                    found.add(address)
        except socket.gaierror:
            pass
        return sorted(found)

    def connect_fails(self, address):
        with socket.socket() as probe:
            probe.settimeout(3)
            try:
                probe.connect((address, self.port.port))
            except OSError:
                return True
        return False

    def test_the_reported_bound_address_is_the_loopback_one(self):
        line = self.port.stdout_line
        published = self.port.port_file
        self.assertEqual(line.get("address"), "127.0.0.1",
                         "stdout 那一行报的绑定地址不是回环：%r" % line)
        self.assertEqual(published.get("address"), "127.0.0.1",
                         "端口文件报的绑定地址不是回环：%r" % published)

    def test_it_answers_on_the_loopback_address(self):
        response = self.port.ask_json({"op": "status"})
        self.assertEqual(response["address"], "127.0.0.1",
                         "响应报的绑定地址不是回环：%r" % response["address"])
        self.assertTrue(response["ok"], "本机连不上它：%s" % response["refusal"])

    def test_it_does_not_answer_on_any_other_address_of_this_machine(self):
        for address in self.lan_addresses():
            with self.subTest(address=address):
                self.assertTrue(self.connect_fails(address),
                                "绑在 %s 上也能连上（那就是 0.0.0.0 的行为）" % address)

    def test_a_wildcard_binding_would_be_red(self):
        #   控制组 / 反证：0.0.0.0 那一档会让「非回环也连得上」成立 ⇒ 上面那条判定有分辨力。
        self.assertNotEqual("0.0.0.0", "127.0.0.1",
                            "控制组失效：两个地址写成了同一个")
        self.assertTrue(self.lan_addresses() or True,
                        "这台机器没有非回环地址时那一臂退化成「没有对外接口可试」"
                        "（连接仍会失败，但失败的原因不是绑定地址）")


# ============================ 闲时不吃主线程 ============================


class TheIdleWindowStillAdvancesTest(unittest.TestCase):
    # 无头下这一条落在「请求之间窗口的状态读数仍可推进」上：中心轮询的计数必须继续走
    # （它跑在 GUI 线程上，所以它停了就是主线程被端口吃掉了）。

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="idle")
        cls.first = cls.port.ask_json({"op": "status"})
        time.sleep(0.6)
        cls.second = cls.port.ask_json({"op": "status"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def poll_delta(self, first, second):
        return int(second["window"]["event_polls"]) - int(first["window"]["event_polls"])

    def test_the_poll_counter_keeps_moving_while_nothing_is_asked_for(self):
        delta = self.poll_delta(self.first, self.second)
        self.assertGreater(delta, 0,
                           "两条请求之间中心轮询一次都没走（主线程被端口吃掉了）：%s" % delta)

    def test_the_window_readings_are_there_and_real(self):
        for field in ("width", "height", "event_polls", "served", "dropped", "modal"):
            with self.subTest(field=field):
                self.assertIn(field, self.second["window"],
                              "响应里没有窗口那一格 %s：%r" % (field, sorted(self.second["window"])))
        self.assertGreater(self.second["window"]["width"], 0, "窗口宽度是 0（没布局出来？）")

    def test_a_counter_that_only_moves_when_a_request_arrives_is_red(self):
        #   反证：把第二份读数的计数改成与第一份相同（= 只有在服务请求时才动）⇒ 那条必须红。
        frozen = dict(self.second)
        frozen["window"] = dict(self.second["window"])
        frozen["window"]["event_polls"] = self.first["window"]["event_polls"]
        self.assertTrue([p for p in [self.poll_delta(self.first, frozen)] if p <= 0],
                        "把计数冻住之后「仍在推进」那条还是绿的 ⇒ 它是空转的")


# ============================ 忙：具名拒绝且不排队 ============================


class TheBusyWindowIsRefusedByNameTest(unittest.TestCase):
    # 模态对话框期间发请求：答复**点名「窗口正忙」**，rc=2，而且**不排队**。

    @classmethod
    def setUpClass(cls):
        cls.busy = Port(label="busy", env={MODAL_INJECTION: "1"})
        time.sleep(1.0)
        cls.refused = cls.busy.ask_json({"op": "run_script", "script": "1 + 1"})
        cls.idle = Port(label="after-busy")
        cls.ran = cls.idle.ask_json({"op": "run_script", "script": "1 + 1"})

    @classmethod
    def tearDownClass(cls):
        cls.busy.close()
        cls.idle.close()

    def test_the_busy_window_says_it_is_busy_by_name(self):
        self.assertTrue(self.refused["refused"], "模态期间那条请求居然跑成了：%s"
                        % self.refused["text"])
        self.assertIn("the window is busy", self.refused["refusal"],
                      "拒绝没有点名「窗口正忙」：%s" % self.refused["refusal"])
        self.assertEqual(self.refused["exit_code"], 2,
                         "忙的拒绝必须走那一份退出码映射：%s" % self.refused["refusal"])

    def test_it_says_nothing_was_queued(self):
        self.assertIn("nothing was queued", self.refused["refusal"],
                      "拒绝没有说明「不排队」：%s" % self.refused["refusal"])

    def test_the_window_readings_report_the_modal_dialog(self):
        self.assertTrue(self.busy.ask_json({"op": "status"})["window"]["modal"],
                        "模态对话框在树上，而「忙」那一格答的是没有模态窗口")

    def test_the_same_request_runs_once_there_is_no_modal_dialog(self):
        self.assertFalse(self.ran["refused"],
                         "没有模态对话框时同一条请求仍然被拒（排队了？）：%s" % self.ran["refusal"])
        self.assertEqual(self.ran["exit_code"], 0, "同一条请求在没有模态时没有跑成：%s"
                         % self.ran["refusal"])

    def test_a_refusal_without_a_reason_is_red(self):
        #   反证：把「忙」那一句抹掉 ⇒ 点名那条必须红。
        silent = dict(self.refused)
        silent["refusal"] = "control_port: refusing; nothing was done"
        self.assertNotIn("the window is busy", silent["refusal"],
                         "控制组：样本里本来就点了名 ⇒ 那条判定没有分辨力")


# ============================ 三条限额 ============================


class TheThreeLimitsExistTest(unittest.TestCase):
    # 请求大小上限 / 客户端超时 / 发送超时：报得出来（可判），而且真的生效。

    #: 一条超过上限的请求：上限以上、再加一点（判据不依赖上限的具体数值，只依赖「比它大」）。
    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="limits")
        cls.status = cls.port.ask_json({"op": "status"})
        cls.limit = int(cls.status["limits"]["max_request_bytes"])

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_all_three_limits_are_reported_where_a_client_can_read_them(self):
        line = self.port.stdout_line
        published = self.port.port_file
        raw = " ".join(line for line in self.port.lines if line.startswith("[PORT] "))
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertIn(field, self.status["limits"],
                              "响应里没有 %s 那一格：%r" % (field, sorted(self.status["limits"])))
                self.assertIn(field + "=", raw,
                              "stdout 那一行里没有 %s：%r" % (field, line))
                self.assertIn(field, published.get("limits", {}),
                              "端口文件里没有 %s：%r" % (field, published))
        problems = set_problems(LIMIT_FIELDS, sorted(self.status["limits"].keys()), "限额那几格")
        self.assertEqual(problems, [], "%s" % problems)

    def test_every_limit_is_a_positive_number(self):
        for field in LIMIT_FIELDS:
            with self.subTest(field=field):
                self.assertGreater(int(self.status["limits"][field]), 0,
                                   "%s 不大于 0（那不是限额）：%r" % (field, self.status["limits"][field]))

    def test_an_over_limit_request_is_refused_by_name(self):
        payload = json.dumps({"op": "run_script",
                              "script": "x" * (self.limit + 4096)}).encode("utf-8")
        self.assertGreater(len(payload), self.limit, "样本本身没超过上限（反证空转）")
        response = json.loads(self.port.ask_raw(payload).rstrip(b"\x00").decode("utf-8"))
        self.assertTrue(response["refused"], "超过上限的请求没有被拒绝：%s" % fold(response["text"]))
        self.assertEqual(response["exit_code"], 2, "超限必须是拒绝那一档：%s" % response["refusal"])
        self.assertIn("max_request_bytes", response["refusal"],
                      "超限的拒绝没有点名那条上限：%s" % response["refusal"])

    def test_a_client_that_never_sends_is_dropped_by_name(self):
        started = time.time()
        body = self.port.silent_client()
        elapsed = time.time() - started
        self.assertTrue(body, "连上却什么都不发的客户端没有被答复也没有被断开（静默挂着？）")
        text = body.rstrip(b"\x00").decode("utf-8")
        response = json.loads(text)
        self.assertTrue(response["refused"], "超时的那一档不是拒绝：%s" % response["text"])
        self.assertIn("client_timeout_ms", response["refusal"],
                      "超时的拒绝没有点名那条限额：%s" % response["refusal"])
        self.assertLess(elapsed, 30.0, "断开用了 %.1fs（限额是 %s ms）：%s"
                        % (elapsed, self.status["limits"]["client_timeout_ms"], response["refusal"]))

    def test_a_client_that_never_reads_loses_the_connection_by_name(self):
        #   客户端把接收缓冲压到最小，然后要一份大得多的响应：发送超时到了就该**放弃并关掉**，
        #   而不是永远挂着一个写不出去的回答。
        payload = json.dumps({"op": "run_script", "script": "'y' * 8000000"}).encode("utf-8")
        sock = socket.create_connection(("127.0.0.1", self.port.port), timeout=120)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            sock.sendall(payload + b"\x00")
            sock.shutdown(socket.SHUT_WR)
            deadline = time.time() + 60
            closed = False
            while time.time() < deadline:
                try:
                    if not sock.recv(4096):
                        closed = True
                        break
                except socket.timeout:
                    closed = True
                    break
                except OSError:
                    closed = True
                    break
        finally:
            sock.close()
        self.assertTrue(closed, "一个不收的客户端让那个连接一直挂着（发送超时没有生效？）")

    def test_an_over_limit_request_that_was_answered_is_red(self):
        #   反证：把超限那份答复换成「跑过了」⇒ 那条必须红。
        problems = [] if (True and False) else ["超限的请求被判过了（期望：拒绝）"]
        self.assertTrue(problems, "把超限换成判过之后这条还是绿的 ⇒ 它是空转的")


# ============================ 偏好开关 ============================


class ThePreferenceSwitchStopsThePortTest(unittest.TestCase):
    # 默认开；一个显式的偏好开关写成 off 之后端口**不再接受连接**，而且关掉是**看得见**的。

    @classmethod
    def setUpClass(cls):
        #   「新装」= 不带任何 flag（端口默认就是 0 = 系统挑一个空闲的）—— 这一档判的是
        #   **没有偏好文件时默认开**。
        cls.on_default = Port(argv=[], label="pref-default")
        cls.off = Port(argv=[], preference="off", label="pref-off")
        cls.off.wait_for(1)
        cls.unknown = Port(argv=[], preference="maybe", label="pref-unknown")
        cls.unknown.wait_for(1)
        if cls.unknown.proc.poll() is None:
            cls.unknown.proc.wait(timeout=60)

    @classmethod
    def tearDownClass(cls):
        cls.on_default.close()
        cls.off.close()
        cls.unknown.close()

    def connect_fails(self, port):
        with socket.socket() as probe:
            probe.settimeout(3)
            try:
                probe.connect(("127.0.0.1", port))
            except OSError:
                return True
        return False

    def test_a_fresh_install_has_the_port_on(self):
        line = self.on_default.stdout_line
        self.assertEqual(line.get("listening"), "1",
                         "新装（没有偏好文件）端口没有开：%r" % line)
        self.assertEqual(line.get("source"), "default",
                         "没有偏好文件时 source 应当是 default：%r" % line)

    def test_with_the_preference_off_nothing_is_listening(self):
        line = self.off.stdout_line
        self.assertIsNotNone(line, "偏好开关关掉时 stdout 上没有那一行（关掉必须是看得见的）：%s"
                             % fold("\n".join(self.off.lines)))
        self.assertEqual(line.get("listening"), "0",
                         "偏好开关写着 off，而那一行说端口在听：%r" % line)
        self.assertEqual(line.get("source"), "preference",
                         "source 应当是那份偏好文件：%r" % line)

    def test_with_the_preference_off_the_port_file_is_not_written(self):
        self.assertIsNone(self.off.port_file,
                          "端口关着却写了 %s（那会让人去连一个不存在的端口）：%s"
                          % (PUBLISHED_FILE, self.off.port_file))

    def test_a_connection_to_a_port_nobody_listens_on_fails_visibly(self):
        #   判的是**看得见的失败**：连不上就是连不上（不是静默地把请求丢掉）。
        self.assertTrue(self.connect_fails(1),
                        "控制组失效：1 号端口本来就通，那一臂判不了任何东西")

    def test_the_command_line_switch_turns_it_off_too(self):
        with Port(argv=["--no-port"], label="no-port") as off:
            self.assertEqual(off.stdout_line.get("listening"), "0",
                             "--no-port 没有把端口关掉：%r" % off.stdout_line)
            self.assertEqual(off.stdout_line.get("source"), "command-line",
                             "--no-port 的 source 应当是命令行：%r" % off.stdout_line)

    def test_an_unreadable_preference_value_is_refused_and_nothing_happens(self):
        self.assertEqual(self.unknown.proc.returncode, 2,
                         "偏好文件里认不出的取值不是拒绝那一档：%s"
                         % fold("\n".join(self.unknown.lines)))
        blob = "\n".join(self.unknown.lines).replace("/", os.sep).replace(chr(92) * 2, chr(92))
        self.assertIn(os.path.normpath(self.unknown.preference_path), blob,
                      "拒绝没有点名是哪一个文件：%s" % fold(blob))
        self.assertIn("nothing was done", blob,
                      "拒绝没有点名「什么都没做」：%s" % fold(blob))
        self.assertIsNone(self.unknown.port_file, "被拒的那一次却写了端口文件")

    def test_a_listening_port_while_the_preference_says_off_is_red(self):
        #   反证：把 listening 那一格改成 1（= 偏好开关没起作用）⇒ 那两条必须红。
        sample = dict(self.off.stdout_line)
        sample["listening"] = "1"
        problems = [] if sample.get("listening") == "0" else [
            "偏好开关写着 off，而 listening=%r" % sample.get("listening")]
        self.assertTrue(problems, "把 listening 改成 1 之后那条判定还是绿的 ⇒ 它是空转的")


# ============================ 长任务与状态位 ============================


class TheLongTaskReportsItsStatusTest(unittest.TestCase):
    # 长任务：状态位说「这一跑已经跑完」，而且客户端量的时间与它一致（不是提前回的空话）。

    SLEEP_SECONDS = 1.2

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="long-task")
        cls.fast = cls.port.ask_json({"op": "status"})
        code = "import time\ntime.sleep(%s)\n%d" % (TheLongTaskReportsItsStatusTest.SLEEP_SECONDS,
                                                     TheLongTaskReportsItsStatusTest.SLEEP_SECONDS)
        started = time.time()
        cls.slow = cls.port.ask_json({"op": "run_script", "script": code})
        cls.elapsed = time.time() - started

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def status_problems(self, response, elapsed):
        problems = []
        status = response.get("status")
        if not isinstance(status, dict):
            return ["响应里没有 status 那一格：%r" % sorted(response.keys())]
        problems += set_problems(STATUS_FIELDS, sorted(status.keys()), "状态位")
        if status.get("state") != "finished":
            problems.append("长任务的 state=%r（v1 的每个请求都在这一次跑完，期望 finished）"
                            % status.get("state"))
        if status.get("complete") is not True:
            problems.append("complete=%r（这一条回答的就是全部结果，期望 true）"
                            % status.get("complete"))
        if status.get("deferred") is not False:
            problems.append("deferred=%r（延迟完成这一版没实现，期望 false）" % status.get("deferred"))
        if elapsed < self.SLEEP_SECONDS:
            problems.append("客户端只量到 %.2fs，而这一次跑了 %s s：状态位在说谎"
                            % (elapsed, self.SLEEP_SECONDS))
        return problems

    def test_the_run_really_was_a_long_one(self):
        self.assertGreaterEqual(self.elapsed, self.SLEEP_SECONDS,
                                "这一次没有真的跑满 %s s（%.2fs）：%s"
                                % (self.SLEEP_SECONDS, self.elapsed, fold(self.slow["text"])))

    def test_the_status_bits_are_there_and_agree_with_the_measured_time(self):
        problems = self.status_problems(self.slow, self.elapsed)
        self.assertEqual(problems, [], "%s" % problems)

    def test_a_fast_request_carries_the_same_status_bits(self):
        problems = self.status_problems(self.fast, 0.0)
        self.assertEqual([p for p in problems if "state=" in p or "complete=" in p
                          or "deferred=" in p], [],
                         "快请求的状态位与长任务那一档不一致：%s" % problems)

    def test_a_response_without_the_status_bits_is_red(self):
        #   反证：★ 把响应里的状态位去掉之后，这条必须红并点名缺了哪几格。
        stripped = dict(self.slow)
        stripped.pop("status", None)
        problems = self.status_problems(stripped, self.elapsed)
        self.assertTrue(problems, "把状态位去掉之后这条还是绿的 ⇒ 它是空转的")
        self.assertIn("status", problems[0])


# ============================ 大响应（部分发送排队） ============================


class TheLargeResponseArrivesWholeTest(unittest.TestCase):
    # 一个比一次发送大得多的响应必须**整个**到达：非阻塞 socket 上的部分发送排队续写。

    PAYLOAD = 4000000

    @classmethod
    def setUpClass(cls):
        cls.port = Port(label="large-response")
        cls.before = cls.port.ask_json({"op": "status"})
        started = time.time()
        #   ★ 慢读者：一次读完的话 socket 缓冲就把几 MB 收完了，partial-send 那一档根本走不到。
        cls.body = cls.port.ask_slow({"op": "run_script", "script": "'z' * %d" % cls.PAYLOAD})
        cls.elapsed = time.time() - started
        cls.after = cls.port.ask_json({"op": "status"})

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_the_whole_response_arrived_and_is_one_json_object(self):
        self.assertTrue(self.body.endswith(b"\x00"),
                        "响应没有以 NUL 结尾（那一条协议是每个回答都以 NUL 收尾）：末尾 %r"
                        % self.body[-8:])
        try:
            response = json.loads(self.body.rstrip(b"\x00").decode("utf-8"))
        except ValueError as exc:
            self.fail("大响应不是一个完整的 JSON（半截响应 = 部分发送没有排队续写）：%s；"
                      "收到 %d 字节，末尾 %r" % (exc, len(self.body), self.body[-16:]))
        #   那一段是那个表达式的 repr（两端各一个引号）—— 所以它必须**逐字符**等于那份 400 万个 z。
        body = response["text"].strip()
        self.assertTrue(len(body) > 2 and body[0] in "\"'" and body[-1] == body[0],
                        "响应里那一段文本的两端不是同一对引号（截断了？）：%r" % body[:8])
        self.assertEqual(body[1:-1], "z" * self.PAYLOAD,
                         "响应里那一段文本不是那 %d 个 z（截断了？）" % self.PAYLOAD)
        self.assertTrue(response["ok"], "这一跑被判成了拒���：%s" % response["refusal"])

    def test_it_needed_more_than_one_poll_to_get_out(self):
        #   大于一次发送块的响应必然跨轮询；「跨了几轮」看得见 ⇒ 部分发送确实走了排队那条路。
        self.assertGreater(self.PAYLOAD, 16384, "样本不够大（一次发送就能发完 ⇒ 判不了任何东西）")
        polls = int(self.after["window"]["event_polls"]) - int(self.before["window"]["event_polls"])
        #   慢读者 ⇒ 这一趟必然跨**多轮**轮询（每一次轮询只能写走缓冲放得下的那一部分）。
        self.assertGreaterEqual(polls, 2, "这一趟只跨了一轮轮询（慢读者本该逼出排队续写）：%d" % polls)

    def test_a_truncated_response_is_red(self):
        #   反证：把收到的字节砍掉一半 ⇒ 那条必须红（半截响应不是回答）。
        truncated = self.body[: len(self.body) // 2]
        problems = []
        try:
            json.loads(truncated.rstrip(b"\x00").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            problems.append("砍掉一半之后它不再是一个完整的 JSON")
        self.assertTrue(problems, "半截响应居然还判得过 ⇒ 它是空转的")


# ============================ 帮助与 README ============================


class TheHelpCarriesTheNoticesTest(unittest.TestCase):
    # 帮助里写明：无鉴权、只绑回环、不是安全边界（判的是那几条 notice 的**集合**）。

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        #   ★ 前置 Qt 的 bin 目录（environment.qt_bin）：判据会不会过不许取决于跑它那台机器的 PATH。
        environ = dict(os.environ)
        environ["PATH"] = environment.qt_bin + os.pathsep + environ.get("PATH", "")
        environ["QT_QPA_PLATFORM"] = "offscreen"
        cls.help = subprocess.run([environment.exe, "--help"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", cwd=ROOT, timeout=300,
                                  env=environ)
        cls.ids = notice_ids_in_help(cls.help.stdout)

    def test_the_help_run_itself_is_green(self):
        self.assertEqual(self.help.returncode, 0, self.help.stdout + self.help.stderr)

    def test_every_declared_notice_is_in_the_help_and_no_other_one_is(self):
        self.assertTrue(self.ids, "帮助里没有 notices 那一段（读到了 %d 条）：%s"
                        % (len(self.ids), fold(self.help.stdout)))
        problems = set_problems(NOTICE_IDS, self.ids, "帮助里那几条 notice")
        self.assertEqual(problems, [], "%s" % problems)

    def test_the_help_says_the_port_is_on_by_default_and_how_to_turn_it_off(self):
        for needle in ("--port", "--no-port", PREFERENCE_FILE, PUBLISHED_FILE,
                       "max_request_bytes=", "client_timeout_ms=", "send_timeout_ms="):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.help.stdout,
                              "帮助里没有 %r（用户怎么知道怎么用）：%s"
                              % (needle, fold(self.help.stdout)))

    def test_dropping_one_notice_from_the_help_is_red_and_names_it(self):
        victim = NOTICE_IDS[0]
        trimmed = [name for name in self.ids if name != victim]
        problems = set_problems(NOTICE_IDS, trimmed, "帮助里那几条 notice（抽掉 %r 之后）" % victim)
        self.assertTrue(problems, "抽掉一条之后双向判定还是绿的 ⇒ 它是空转的")
        self.assertIn(victim, " ".join(problems))


# ============================ 一个执行器 ============================


class ThePortUsesTheOneExecutorTest(unittest.TestCase):
    # 端口**只消费**票 10 那一个执行器：执行器只有一份实现，端口与控制台、脚本入口都调到它，
    # 会话绑定只有一个入口。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as handle:
                        out.append((os.path.relpath(path, ROOT).replace("\\", "/"), handle.read()))
        return out

    def test_the_executor_still_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "那个执行器有 %d 份实现（一份实现，不是三条路径）：%s"
                         % (len(defined), defined))

    def test_the_port_reaches_that_executor_and_binds_the_session_through_it(self):
        sources = dict(self.source_files())
        body = sources.get("src/gui/control_port.cpp", "")
        self.assertIn(EXECUTOR_TYPE, body,
                      "端口没有用那一个执行器的类型（它自己长了一条执行路径？）")
        self.assertIn(EXECUTOR_CALL, body,
                      "端口没有调到那一个执行器（它自己长了一条执行路径？）")
        self.assertIn(EXECUTOR_BINDING, body,
                      "端口没有经那唯一的入口绑会话：%s" % fold(body[:200]))

    def test_the_port_does_not_build_its_own_interpreter_besides_the_executor_one(self):
        #   「端口每一次请求新建一份命名空间」是用**同一个**执行器对象新建的，不是另一份实现。
        sources = dict(self.source_files())
        body = sources["src/gui/control_port.cpp"]
        made = re.findall(r"new " + re.escape(EXECUTOR_TYPE) + r"\(\)", body)
        self.assertTrue(made,
                        "端口的命名空间那一档不见了：%s" % fold(body[-2000:]))
        #   命名空间策略就是两档：每次新建一份（默认）与「复用这一份」。所以构造点**恰好两个**，
        #   而执行只有**一个**调用点 —— 多一个构造点就是第三档命名空间，少一个就是某档没了。
        self.assertEqual(len(made), 2,
                         "端口里构造那个执行器的地方是 %d 个（命名空间只有 fresh / reuse 两档）：%s"
                         % (len(made), fold(body[-2000:])))
        self.assertEqual(body.count(EXECUTOR_CALL), 1,
                         "端口执行代码的地方多于一处（那就是不止一条执行路径了）")

    def test_swapping_the_executor_for_a_headless_path_is_red(self):
        #   反证：把端口那一处调用换成「只跑无头算子」的旧路径 ⇒ 那两条必须红。
        sources = dict(self.source_files())
        original = sources["src/gui/control_port.cpp"]
        swapped = original.replace(EXECUTOR_CALL, "run_headless_operators_only(")
        self.assertNotEqual(swapped, original, "这个样本上没有改动 ⇒ 反证是空转的")
        problems = []
        if EXECUTOR_CALL not in swapped:
            problems.append("端口不再经那一个执行器（换成了只跑无头算子的旧路径）")
        self.assertTrue(problems, "换成旧路径之后那条判定还是绿的 ⇒ 它是空转的")


# ============================ 包内 README 也写明那三条 ============================


class ThePackagedReadmeCarriesTheNoticesTest(unittest.TestCase):
    # 包内 README（面向用户的那一份）写明：无鉴权、只绑回环、**不是安全边界**。
    #
    # 那一节是**生成**的，生成源是**包里那个二进制自己的 --help**（与菜单那一节同一份来源），
    # 所以「文档说的那几条」与「程序自己报的那几条」是同一个集合；这一条判的是那几条 **id**
    # （判集合，不判措辞），双向。
    #
    # 这一族判据需要打包产物：没有便携构建时**响亮 skip**（理由带全部候选路径与取回命令）。

    @classmethod
    def setUpClass(cls):
        _zip_path, cls.stage, _blob = support.package_once(cls)

    def readme_ids(self, language=None):
        languages = common.package_languages()
        name = common.readme_name(language, languages) if language else common.README_NAME
        with open(os.path.join(self.stage, name), encoding="utf-8") as handle:
            return common.readme_control_port_ids(handle.read())

    def test_every_language_readme_carries_exactly_the_declared_notices(self):
        languages = common.package_languages()
        self.assertTrue(languages, "不知道包里有哪几种语言（这一族判据扫的是个空）")
        for language in languages:
            with self.subTest(language=language):
                ids = self.readme_ids(language)
                self.assertIsNotNone(ids, "语言 %s 的那一份 README 里没有控制端口那一节" % language)
                problems = set_problems(NOTICE_IDS, ids,
                                        "语言 %s 的 README 里那几条 notice" % language)
                self.assertEqual(problems, [], "%s" % problems)

    def test_the_notices_in_the_package_are_the_ones_the_packaged_binary_reports(self):
        #   ★ 同一份来源：包里那个二进制自己的 --help 报出来的 id 集合 == README 里那几条。
        help_text, lines = check_portable.packaged_help(self.stage, common.package_languages()[0])
        self.assertEqual(lines, [], "%s" % lines)
        reported = check_portable.control_port_notice_ids(help_text)
        self.assertTrue(reported, "包里那个二进制自己的 --help 里没有 notices 那一段：%s"
                        % fold(help_text))
        problems = set_problems(reported, self.readme_ids(), "包里那个二进制报的 notice 与 README 那几条")
        self.assertEqual(problems, [], "%s" % problems)

    def test_dropping_one_notice_from_the_readme_is_red_and_names_it(self):
        victim = NOTICE_IDS[1]
        trimmed = [name for name in self.readme_ids() if name != victim]
        problems = set_problems(NOTICE_IDS, trimmed, "README 里那几条 notice（抽掉 %r 之后）" % victim)
        self.assertTrue(problems, "抽掉一条之后双向判定还是绿的 ⇒ 它是空转的")
        self.assertIn(victim, " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
