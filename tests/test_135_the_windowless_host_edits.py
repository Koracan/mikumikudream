#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""没有窗口的宿主上会话真的能用，且"要宿主能力"的那几条在那台上具名拒绝（票 05）。

判的是什么：

* **装模型 -> 擦洗 -> 编辑 -> 撤销 -> 导出整条**在一台**没有界面层**的宿主上（`mmdm --session start`
  起的那个后台进程）走通，读数**全部取自端口答案**：`state` 那一份的格子、`evidence` 那条读数交出来的
  产物字节数与 sha256、导出那条命令自己报的产物（拿盘上那份文件对着算一遍）。
* **"要宿主能力"的那两条**（读眼前那个窗口 / 把它写成 PNG）在那台宿主上**具名拒绝**（rc=2、什么都没
  做），而**同一句话**在带界面层的那台宿主上也读得到（离屏那个空壳：端口那条路与 Python 出口那条路
  各读一次）——「同一条拒绝在四类前端同码同句」在这一层的读法就是**逐字相同**。
* **那一格没了**：会话状态那一份里没有"有没有窗口"，而它其余的格子与声明表逐格对得上（对账用的是
  tests/test_123_session_state_shape.py 自己那套按声明表算格子的帮手，不在这里抄第二份名录）。
* **要求那一列**：声明表里哪几行要宿主能力（由 tests/test_124_session_actions_are_operators.py 那个
  按位置读行的解析器读回来）—— 它就住在那一处。
* **一处实现**：只碰会话的那半住 src/session（不链 Qt），没有界面层的那台宿主**用它**（而不是自己
  写一份），界面层那一半是它上面的装饰。
* **预览初值归会话**：那台上缺省是导出预览；而"有真窗口 => 实时"这条结论只由窗口那一侧显式说出一次
  （src/ 里那个按平台推的缺省规则整个不在了）。

成对交付（docs/agents/test-disciplines.md §1）—— 每条正控都有自己的反证（都在本模块里，不另起进程）：

* 正控：TheWholeChainTest 的每一条读数都取自**一次真的 起 -> 问 -> 收**（同一个宿主、同一个端口）；
* 反证：把"这一行要宿主能力"那一列翻过来 / 把"没有界面层的那台宿主用它"那一行摘掉，本模块那两个
  帮手必须红并点名（它们在**一株临时的副本**上跑，所以真实的树一个字节都不动）。

不判什么：

* 这台宿主是不是非 Qt 程序、起停与父进程那几格读数：tests/test_133_the_first_windowless_host.py 判；
* 网格那两条按需请求（widgets / window）**不在**这台宿主的表里：tests/test_134 判；
* **整份**会话状态的形状（格数、每一格什么时候在）：tests/test_123 判；这里只判它在**这台真宿主上**
  读回来也对得上，以及那一格不在；
* 没有会话对象的前端（命令行的 `-b --python` 那一跑）上那几条会话动作报的是"缺会话"那一句 —— 那一层
  与"缺窗口"是两件事，不在这一票里。

# WINDOW-MODULE: 本模块起**一次**窗口进程（一台离屏窗口的控制端口）：它给出"同一条具名拒绝在带界面层
#   的那台宿主上逐字相同"的那两个读数（端口那条路 + 同一个进程里的 Python 出口那条路），以及"只碰
#   会话的那一行在它上面照样跑得过"的对照臂。没有窗口的那一台宿主只起 mmdm.exe，一次窗口冷启都不占。
"""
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

import hashing                                    # noqa: E402 —— sha256 那一份实现（全仓只有这一份）
import tmp_root                                   # noqa: E402
from test_92_control_port import Port             # noqa: E402 —— 控制端口那条缝的客户端只有这一份
import test_123_session_state_shape as shape      # noqa: E402 —— 那份文档形状那套帮手只有那一份
from test_124_session_actions_are_operators import parse_rows   # noqa: E402 —— 声明表按位置读行

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t135-windowless-edits")

#: 那两格的**取值**（期望值来自产品那份声明，不是这里编的）。
EXPORT = "export"
THE_CAPABILITY_WIDTH = 1
#: 要**宿主能力**的那两条动作（这一票判的就是这两条在两种宿主上的一句话）。
CAPABILITY_ROWS = ("window", "screenshot")
#: 声明表与那几处实现各住在哪（结构那一半的读数取自这里）。
TABLE = os.path.join(ROOT, "src", "operators", "session_decls.cpp")
SHARED_HOST_HEAD = os.path.join(ROOT, "src", "session", "session_action_host.h")
SHARED_HOST_CPP = os.path.join(ROOT, "src", "session", "session_action_host.cpp")
CLI_HOST = os.path.join(ROOT, "src", "cli", "session_host.cpp")
GUI_EXECUTOR = os.path.join(ROOT, "src", "gui", "session_executor.cpp")
GUI_SHELL = os.path.join(ROOT, "src", "gui", "shell.cpp")
SESSION_SOURCE = os.path.join(ROOT, "src", "session", "app_session.cpp")
#: 那几条读数自己的名字（判词里点它）。
HOST_LINE = "the rows that answer the window in front of this session"


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def fold(text, limit=500):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def environment(data_dir):
    """一次调用的环境：**不继承**跑它那台机器上的注入与数据目录（每一格点名给或不给）。"""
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
    """`mmdm --session start` 起的那台**没有界面层**的宿主：起、问、收。

    这一跑里只有 mmdm.exe（一次窗口冷启都不占），而它判的正是"会话那一面在**没有窗口**的宿主上真的
    能用"。每条请求一条连接、请求的结束就是那个 NUL 字节（与仓里那套裸 socket 客户端同一个约定）。
    """

    def __init__(self, label):
        self.data = os.path.join(TMP, label)
        os.makedirs(self.data, exist_ok=True)
        self.port = None
        self.pid = None
        self.start_stdout = ""
        self.start_stderr = ""

    def start(self):
        proc = subprocess.run([MMDM, "--session", "start"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180, cwd=ROOT,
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

    def ask(self, request, timeout=300):
        """一条请求一封答案。-> dict"""
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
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
        """让这一台退：**不带端口号**（哪一台由它自己写下的那份端口文件说，见 test_136）。"""
        proc = subprocess.run([MMDM, "--session", "stop"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=180, cwd=ROOT, env=environment(self.data))
        return proc.returncode


def params_for(name):
    return {"path": "only-if-real-window.png"} if name == "screenshot" else {}


def as_int(value, default=-1):
    """那一格当一个整数读；读不回来（缺席 / 不是数）就是 default。0 是一个**值**，不是"没有"。"""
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
    """这一跑真的跑过了（判定是、rc=0）—— 没跑就把那一句回答贴出来。"""
    if answer.get("exit_code") != 0 or not answer.get("ok"):
        raise AssertionError("%s did not run: exit=%r refused=%r %s"
                             % (label, answer.get("exit_code"), answer.get("refused"),
                                fold(answer.get("refusal") or answer.get("text") or "")))
    return answer


def sha256_file(path):
    """盘上那些字节的 sha256（那一份实现住 tools/hashing.py，这里不自己算一遍）。"""
    return hashing.sha256_file(path)


# ============================ 一、整条链（正控） ============================


class TheWholeChainTest(unittest.TestCase):
    """没有窗口的宿主上：装模型与动作、擦洗、编辑、撤销、导出 —— 每一条读数都从端口答案读。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.host = WindowlessHost("the-chain").start()
        cls.empty = state_of(cls.host.action("state"))
        cls.opened_model = ran(cls.host.action("open_model", {"path": MODEL}), "open_model")
        cls.opened_motion = ran(cls.host.action("open_motion", {"path": MOTION}), "open_motion")
        cls.scrubbed = ran(cls.host.action("set_frame", {"frame": 5}), "set_frame")
        cls.selected = ran(cls.host.action("select_bone", {"index": 1}), "select_bone")
        #   一条**只碰会话**的按需读数：装配（那批"要上传的字节"）。它要**同一对像素**（相机矩阵的
        #   aspect 与拾取用的是同一对，而那一对是这一台宿主自己交的）—— 没交过的话它会具名拒绝。
        cls.appearance = ran(cls.host.action("appearance"), "appearance")
        cls.before_edit = ran(cls.host.action("evidence"), "evidence (before the edit)")
        cls.edited = ran(cls.host.action("edit_pose", {"component": "rx", "value": 0.25}), "edit_pose")
        cls.after_edit = ran(cls.host.action("evidence"), "evidence (after the edit)")
        cls.the_state = state_of(cls.host.action("state"))
        cls.undone = ran(cls.host.action("undo"), "undo")
        cls.after_undo = ran(cls.host.action("evidence"), "evidence (after the undo)")
        cls.out = os.path.join(TMP, "baked.vmd")
        if os.path.isfile(cls.out):
            os.remove(cls.out)
        cls.exported = ran(cls.host.action("export_baked_vmd", {"path": cls.out}), "export_baked_vmd")
        cls.refusals = dict((name, cls.host.action(name, params_for(name)))
                            for name in CAPABILITY_ROWS)
        cls.final = state_of(cls.host.action("state"))
        cls.stop_rc = cls.host.stop()
        print("[T135] the windowless host: port=%s pid=%s; bones=%s frame=%s end=%s; the edit moved the"
              " encoded bytes %s -> %s; after the undo %s; the export wrote %s bytes"
              % (cls.host.port, cls.host.pid, cls.the_state.get("bones"), cls.the_state.get("frame"),
                 cls.the_state.get("end_frame"), str(data_of(cls.before_edit).get("product_sha256"))[:12],
                 str(data_of(cls.after_edit).get("product_sha256"))[:12],
                 str(data_of(cls.after_undo).get("product_sha256"))[:12],
                 os.path.getsize(cls.out) if os.path.isfile(cls.out) else -1))

    def test_the_host_started_and_its_session_is_empty(self):
        self.assertGreater(self.host.port or 0, 0, "the host published no port: %s"
                           % fold(self.host.start_stdout + self.host.start_stderr))
        self.assertFalse(self.empty.get("has_session"),
                         "the session of a host that has just started is not empty: %s"
                         % json.dumps(self.empty, sort_keys=True))
        self.assertIn("surface", self.empty, "the state answer carries no surface cell: %s"
                      % json.dumps(self.empty, sort_keys=True))

    def test_the_model_and_the_motion_really_loaded(self):
        self.assertTrue(self.the_state.get("has_model"), "the model did not load: %s"
                        % json.dumps(self.the_state, sort_keys=True))
        self.assertTrue(self.the_state.get("has_motion"), "the motion did not load: %s"
                        % json.dumps(self.the_state, sort_keys=True))
        self.assertGreater(int(self.the_state.get("bones") or 0), 0,
                           "the loaded model reports no bone at all: %s"
                           % json.dumps(self.the_state, sort_keys=True))
        self.assertEqual(as_int(self.the_state.get("end_frame")), 40,
                         "the live range of the motion that was loaded is not what the motion says: %s"
                         % json.dumps(self.the_state, sort_keys=True))

    def test_the_cursor_really_moved_to_the_frame_that_was_asked_for(self):
        self.assertEqual(as_int(state_of(self.scrubbed).get("frame")), 5,
                         "the cursor is not on the frame this request asked for: %s"
                         % fold(self.scrubbed.get("text") or ""))

    def test_the_edit_really_went_through_the_write_back_seam(self):
        line = "\n".join(account_lines_of(self.edited))
        self.assertEqual(as_int(state_of(self.edited).get("undo_depth"), 0), 1,
                         "the edit left no undo entry: %s" % fold(self.edited.get("text") or ""))
        self.assertIs(state_of(self.edited).get("dirty"), True,
                      "the edit did not move the save point: %s" % fold(self.edited.get("text") or ""))
        self.assertIn("motion_set_key", line,
                      "the edit did not go through the write-back seam (the account line names it): %s"
                      % fold(line))
        self.assertEqual(len(account_lines_of(self.edited)), 1,
                         "one action left %d line(s) on the session's own account: %r"
                         % (len(account_lines_of(self.edited)), account_lines_of(self.edited)))

    def test_the_assembly_runs_on_the_canvas_this_host_handed_over(self):
        """装配在这台上跑得起来：那一对像素是**这一台宿主自己交的**（没交过 ⇒ 那句话会是具名拒绝）。"""
        self.assertGreater(as_int(data_of(self.appearance).get("upload_vertices"), 0), 0,
                           "the assembly produced no vertices on a host with no window: %s"
                           % fold(json.dumps(data_of(self.appearance))[:300]))
        self.assertTrue(data_of(self.appearance).get("upload_batch_sha256"),
                        "the assembly carries no content digest: %s"
                        % fold(json.dumps(data_of(self.appearance))[:300]))
        self.assertIn("vertices", self.appearance.get("text") or "",
                      "the answer's own line does not report what was assembled: %s"
                      % fold(self.appearance.get("text") or ""))

    def test_the_edit_changed_the_bytes_this_session_encodes_to(self):
        self.assertTrue(data_of(self.before_edit).get("product_sha256"),
                        "the evidence reading before the edit carries nothing: %s"
                        % fold(json.dumps(self.before_edit)))
        self.assertNotEqual(data_of(self.before_edit).get("product_sha256"),
                            data_of(self.after_edit).get("product_sha256"),
                            "the edit did not change the bytes this session encodes to: %s"
                            % fold(json.dumps(data_of(self.after_edit))))

    def test_undo_really_stepped_back_to_those_bytes(self):
        self.assertEqual(as_int(state_of(self.undone).get("undo_cursor")), 0,
                         "the undo did not step the cursor back: %s" % fold(self.undone.get("text") or ""))
        self.assertEqual(data_of(self.after_undo).get("product_sha256"),
                         data_of(self.before_edit).get("product_sha256"),
                         "after the undo this session does not encode to the bytes it encoded to before"
                         " the edit: %s" % fold(json.dumps(data_of(self.after_undo))))

    def test_the_export_wrote_the_product_it_reported(self):
        text = self.exported.get("text") or ""
        self.assertTrue(os.path.isfile(self.out), "the export answered rc=0 and wrote nothing: %s"
                        % fold(text))
        reported_bytes = int(text.split(" bytes")[0].split()[-1])
        reported_sha = text.split("sha256=")[1].split(";")[0].split(")")[0].strip()
        self.assertEqual(reported_bytes, os.path.getsize(self.out),
                         "the export reported %d bytes and the file on disk is %d: %s"
                         % (reported_bytes, os.path.getsize(self.out), fold(text)))
        self.assertEqual(reported_sha, sha256_file(self.out),
                         "the sha256 the export reported is not the one on disk: %s" % fold(text))

    def test_the_state_document_lost_the_window_cell_and_kept_the_rest_in_order(self):
        """那一格不在（它是**宿主**的事实），而其余每一格与声明表逐格对得上（两向、顺序也算）。"""
        self.assertNotIn("has_window", self.the_state,
                         "the session state document still carries the window cell: %s"
                         % json.dumps(self.the_state, sort_keys=True))
        wanted = shape.expected_cells(shape.read_declared_cells(), True, False, False, False, False)
        problems = shape.shape_problems("a real answer from a host with no window", self.the_state,
                                        wanted)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_preview_starts_as_the_export_preview_here(self):
        self.assertEqual(self.the_state.get("preview"), EXPORT,
                         "a host with no window does not read the export preview: %s"
                         % json.dumps(self.the_state, sort_keys=True))

    def test_the_counter_proof_the_chain_moved_the_session_at_all(self):
        """反证（这一段读数不是空转的）：装的不是空会话、编辑真的动了字节、缺省预览不是随手一个值。"""
        control = []
        if self.the_state.get("has_model") is not True:
            control.append("the session has no model => every reading above would be about an empty one")
        if str(data_of(self.before_edit).get("product_sha256")) == \
                str(data_of(self.after_edit).get("product_sha256")):
            control.append("the edit did not move the encoded bytes => 'the undo brought them back'"
                           " judged nothing")
        if self.the_state.get("preview") == self.empty.get("preview") and self.empty.get("has_session"):
            control.append("the preview reads the same before and after loading => it is not a reading")
        self.assertEqual(control, [], "\n".join(control))


# ============================ 二、同一条具名拒绝 ============================


class TheNamedRefusalTest(unittest.TestCase):
    """要宿主能力的那两条：没有那种能力的宿主上具名拒绝，而**同一句话**在带界面层的宿主上也读得到。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.windowless = WindowlessHost("the-refusal").start()
        cls.control = ran(cls.windowless.action("state"), "state (the control arm)")
        cls.without_a_window = dict((name, cls.windowless.action(name, params_for(name)))
                                   for name in CAPABILITY_ROWS)
        cls.after = state_of(cls.windowless.action("state"))
        cls.windowless.stop()
        #  带界面层的那一台：一台**离屏**窗口（空壳不算窗口）—— 同一个进程里给出两条路的读数。
        cls.port = Port(label="t135-offscreen")
        if cls.port.port is None:
            raise AssertionError("the offscreen window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.with_a_shell = dict((name, cls.port.ask_json(
            {"op": "run_operator", "operator": name, "context": "invoke", "params": params_for(name)}))
            for name in CAPABILITY_ROWS)
        cls.script = cls.port.ask_json({"op": "run_script", "context": "invoke", "script": (
            "import mmdm\n"
            "for _name in ('window', 'screenshot'):\n"
            "    try:\n"
            "        mmdm.invoke_operator(_name, **({'path': 'only-if-real-window.png'}"
            " if _name == 'screenshot' else {}))\n"
            "        print('RAN %s' % _name)\n"
            "    except mmdm.ContextRefusedError as exc:\n"
            "        print('REFUSED %s :: %s' % (_name, str(exc)))\n")})
        cls.control_on_the_window = cls.port.ask_json({"op": "run_operator", "operator": "state",
                                                       "context": "invoke"})
        cls.port.close()
        print("[T135] the refusal on a host with no window: %s"
              % fold(cls.without_a_window["window"].get("refusal") or ""))

    def test_the_two_rows_are_refused_by_name_on_a_host_with_no_window(self):
        for name, answer in sorted(self.without_a_window.items()):
            with self.subTest(operator=name):
                self.assertIs(answer.get("refused"), True,
                              "%s was not refused on a host with no window: exit=%r refusal=%r"
                              % (name, answer.get("exit_code"), fold(answer.get("refusal") or "")))
                self.assertEqual(answer.get("exit_code"), 2,
                                 "%s was refused with exit_code=%r (a refusal is 2)"
                                 % (name, answer.get("exit_code")))
                self.assertTrue((answer.get("refusal") or "").startswith(name + ":"),
                                "the refusal does not name the action it refused: %r"
                                % answer.get("refusal"))
                self.assertIn("window", answer.get("refusal") or "",
                              "the refusal does not name what is missing: %r" % answer.get("refusal"))

    def test_the_refusal_did_nothing_to_the_session(self):
        for name, answer in sorted(self.without_a_window.items()):
            with self.subTest(operator=name):
                self.assertEqual(state_of(answer).get("account_lines"),
                                 state_of(self.control).get("account_lines"),
                                 "%s touched the session's own account: %s"
                                 % (name, fold(json.dumps(state_of(answer)))))
                self.assertEqual(state_of(answer).get("has_session"),
                                 state_of(self.control).get("has_session"),
                                 "%s moved the session: %s" % (name, fold(json.dumps(state_of(answer)))))
        self.assertFalse(self.after.get("has_session"),
                         "a refused action opened a session: %s" % json.dumps(self.after, sort_keys=True))

    def test_the_same_sentence_is_read_on_the_host_that_has_the_window_layer(self):
        for name in CAPABILITY_ROWS:
            with self.subTest(operator=name):
                self.assertEqual(self.without_a_window[name].get("refusal"),
                                 self.with_a_shell[name].get("refusal"),
                                 "the same refusal is worded differently on the two hosts: %r vs %r"
                                 % (self.without_a_window[name].get("refusal"),
                                    self.with_a_shell[name].get("refusal")))

    def test_the_python_export_path_says_the_same_sentence_there(self):
        """同一条拒绝在**脚本出口**那条路上也是那一句（那两条路读的是同一处实现）。"""
        for name in CAPABILITY_ROWS:
            with self.subTest(operator=name):
                wanted = "REFUSED %s :: " % name
                line = next((item for item in (self.script.get("text") or "").splitlines()
                             if item.startswith(wanted)), None)
                self.assertIsNotNone(line, "the python export path did not refuse %s: %s"
                                     % (name, fold(self.script.get("text") or "")))
                sentence = line[len(wanted):].strip()
                if sentence.startswith("[FAIL] "):
                    sentence = sentence[len("[FAIL] "):]
                self.assertEqual(sentence, self.without_a_window[name].get("refusal"),
                                 "the script path says another sentence than the port path: %r vs %r"
                                 % (sentence, self.without_a_window[name].get("refusal")))

    def test_a_row_that_only_needs_the_session_still_runs_on_both_hosts(self):
        """对照臂：同一封请求形状下，只碰会话的那一行在两台宿主上都跑（不是"什么都拒绝"）。"""
        self.assertEqual(self.control.get("exit_code"), 0,
                         "the state row was refused on the host with no window: %s"
                         % fold(self.control.get("refusal") or ""))
        self.assertEqual(self.control_on_the_window.get("exit_code"), 0,
                         "the state row was refused on the window host: %s"
                         % fold(self.control_on_the_window.get("refusal") or ""))


# ============================ 三、要求那一列 ============================


def capability_rows(rows):
    """声明表里**要宿主能力**的那些行（按那一列读回来）-> [名字...]。"""
    return sorted(row["name"] for row in rows if row["requirement"] == "NeedsHostCapability")


def requirement_problems(rows):
    """要求那一列的两条读数：哪几行要宿主能力 / 其余每一行都要会话的能力。空 = 一致。"""
    problems = []
    wants = capability_rows(rows)
    if wants != sorted(CAPABILITY_ROWS):
        problems.append("%s: the rows that need the host's own capability are %r; the rows that answer"
                        " the window in front of this session are %r"
                        % (HOST_LINE, wants, sorted(CAPABILITY_ROWS)))
    others = sorted(row["name"] for row in rows if row["requirement"] != "NeedsHostCapability")
    if not others:
        problems.append("%s: not one row declares that it only needs the session => this reading is empty"
                        % HOST_LINE)
    return problems


def install_problems(text, path):
    """没有界面层的那台宿主**用**会话那一侧那一份实现吗（而不是自己写一份）。空 = 一致。"""
    problems = []
    if "SessionActionHost" not in text:
        problems.append("%s: the host that has no interface layer does not name the session-side"
                        " implementation (SessionActionHost)" % path)
    if text.count("use_the_session_actions(") != 1:
        problems.append("%s: it hands the session's actions over %d time(s) (expected exactly one: this"
                        " host has exactly one session)" % (path, text.count("use_the_session_actions(")))
    return problems


class TheRequirementColumnTest(unittest.TestCase):
    """哪几行要宿主能力**只有一处**说：声明表里那一列。"""

    @classmethod
    def setUpClass(cls):
        cls.text = read(TABLE)
        cls.rows = parse_rows(cls.text)
        print("[T135] the rows that need the host's own capability: %s (of %d rows)"
              % (capability_rows(cls.rows), len(cls.rows)))

    def test_the_two_rows_that_answer_the_window_are_the_only_ones_that_need_it(self):
        self.assertGreaterEqual(len(self.rows), 20,
                                "only %d rows were read out of the table => everything below would spin"
                                " on nothing" % len(self.rows))
        problems = requirement_problems(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_proof_a_flipped_column_is_named(self):
        """反证：把那一列翻过来 （要宿主能力的那行写成只碰会话 / 反过来）=> 必须点名那一行。"""
        moved = list(self.rows)
        victim = next((row for row in moved if row["requirement"] == "NeedsHostCapability"), None)
        self.assertIsNotNone(victim, "no row declares that it needs the host's own capability => this"
                                     " counter-proof spins on nothing")
        flipped = [dict(row, requirement="NeedsTheSession") if row["name"] == victim["name"] else row
                   for row in moved]
        problems = requirement_problems(flipped)
        self.assertTrue(problems, "a flipped requirement column went green => this criterion spins on"
                                  " nothing")
        self.assertIn(victim["name"], "\n".join(problems))
        other = next(row for row in moved if row["requirement"] != "NeedsHostCapability")
        widened = [dict(row, requirement="NeedsHostCapability") if row["name"] == other["name"] else row
                   for row in moved]
        problems = requirement_problems(widened)
        self.assertTrue(problems, "a session-only row that claims it needs the host went green")
        self.assertIn(other["name"], "\n".join(problems))


# ============================ 四、一处实现 ============================


def implementation_problems(staged_cli=None):
    """**一处实现**那几条：住哪一层 / 没有界面层的那台宿主用不用它 / 界面层是不是只剩装饰。空 = 一致。"""
    problems = []
    header = read(SHARED_HOST_HEAD)
    if "class SessionActionHost : public mmdm::SessionActions" not in header:
        problems.append("%s: the session-side implementation is not declared there any more"
                        % SHARED_HOST_HEAD)
    source = read(SHARED_HOST_CPP)
    if "#include <Qt" in source or "#include \"gui/" in source:
        problems.append("%s: the session-side implementation reaches into the interface layer or Qt"
                        % SHARED_HOST_CPP)
    problems.extend(install_problems(read(staged_cli) if staged_cli else read(CLI_HOST),
                                     staged_cli or CLI_HOST))
    executor = read(GUI_EXECUTOR)
    if "session_side_.run(" not in executor:
        problems.append("%s: the interface layer no longer hands the session-only rows over to the"
                        " session-side implementation" % GUI_EXECUTOR)
    if 'else if (name == "open_model")' in executor:
        problems.append("%s: the interface layer carries a second copy of the dispatch again"
                        % GUI_EXECUTOR)
    return problems


class TheOneImplementationTest(unittest.TestCase):
    """只碰会话的那半住 src/session；两台宿主用的是**同一个 class**。"""

    def test_the_session_side_implementation_is_where_it_belongs(self):
        problems = implementation_problems()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_proof_a_host_that_keeps_its_own_copy_is_named(self):
        """反证：把"没有界面层的那台宿主用它"那两行摘掉 => 必须点名那个文件。"""
        text = read(CLI_HOST)
        stripped = "\n".join(line for line in text.splitlines()
                             if "use_the_session_actions(" not in line and "SessionActionHost " not in line)
        self.assertNotEqual(text, stripped, "the host that has no interface layer never handed the"
                                           " session's actions over => this counter-proof spins on"
                                           " nothing")
        self.assertEqual(implementation_problems(), [], "the control group is red to begin with")
        stage = os.path.join(TMP, "own-copy", "session_host.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stripped)
        problems = implementation_problems(staged_cli=stage)
        self.assertTrue(problems, "a host that writes its own dispatch is still judged as fine")
        self.assertIn(stage, "\n".join(problems))


# ============================ 五、预览初值 ============================


class ThePreviewDefaultTest(unittest.TestCase):
    """预览初值归会话（导出预览）；"有真窗口 => 实时"只由窗口那一侧显式说一次。"""

    def test_no_platform_rule_survives_anywhere_in_the_product(self):
        found = []
        for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
            for name in names:
                if not name.endswith((".cpp", ".h")):
                    continue
                path = os.path.join(base, name)
                text = read(path)
                if "default_preview_name" in text or "host_.real_window" in text:
                    found.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
        self.assertEqual(found, [], "these files still carry the platform-derived preview default: %r"
                         % found)

    def test_the_session_own_default_is_the_export_preview(self):
        text = read(SESSION_SOURCE)
        self.assertIn("preview_(kPreviewExport), default_preview_(kPreviewExport)", text,
                      "the session's own initial preview is not the export preview any more")

    def test_the_window_host_says_it_once_and_explicitly(self):
        says = []
        for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
            for name in names:
                if not name.endswith((".cpp", ".h")):
                    continue
                path = os.path.join(base, name)
                if "the_host_starts_the_session_in(kPreviewRealTime)" in read(path):
                    says.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
        self.assertEqual(says, ["src/gui/shell.cpp"],
                         "the host that has a real window does not say it (exactly once, and in the"
                         " interface layer) that this session runs the real-time preview: %r" % says)


# ============================ 六、画布那一对是宿主的事实 ============================


def canvas_problems(session_source=None, cli_source=None):
    """「这一台按多大的一块画布装配与拾取」那三条读数。空 = 一致。

    * **会话自己不设初值**：它替每一个忘了交像素的调用方发明一对缺省，等于把"忘了交 ⇒ 具名拒绝"
      那条守卫悄悄撤掉（那条守卫抓的正是这个）；"眼前这块东西多大"是**宿主的事实**。
    * **没有控件的那台宿主显式交一次**（它有一块自己的画布，而且不会变）。
    * **界面层那条路逐字不变**：真控件交真实宽高、离屏那个空壳交 0x0。
    """
    problems = []
    session = read(session_source) if session_source else read(SESSION_SOURCE)
    where = session_source or SESSION_SOURCE
    head = session.find("AppSession::AppSession(HostFacts host)")
    tail = session.find("AppSession::~AppSession")
    if head < 0 or tail < head:
        problems.append("%s: the session's constructor / destructor cannot be located any more" % where)
    elif "set_viewport_size" in session[head:tail]:
        problems.append("%s: the session invents a pair of pixels in its own constructor (that silently"
                        " disarms the guard which catches a caller that forgot to hand one in)" % where)
    cli = read(cli_source) if cli_source else read(CLI_HOST)
    cli_where = cli_source or CLI_HOST
    if cli.count("set_viewport_size(") != 1:
        problems.append("%s: this host hands its canvas over %d time(s) (expected exactly one: it has no"
                        " widget, so that pair does not change)" % (cli_where, cli.count("set_viewport_size(")))
    shell = read(GUI_SHELL)
    for shape in ("set_viewport_size(0, 0)", "set_viewport_size(viewport_->width(), viewport_->height())"):
        if shape not in shell:
            problems.append("%s: the window no longer hands over %r (the interface layer's own path has"
                            " to stay word for word the same)" % (GUI_SHELL, shape))
    return problems


class TheCanvasIsTheHostsFactTest(unittest.TestCase):
    """这一台按多大的一块画布装配与拾取：由**宿主**说，会话自己不发明一对缺省。"""

    def test_the_session_invents_no_default_and_the_host_hands_its_canvas_over(self):
        problems = canvas_problems()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_proof_a_host_that_stops_handing_it_over_is_named(self):
        self.assertEqual(canvas_problems(), [], "the control group is red to begin with")
        text = read(CLI_HOST)
        stripped = "\n".join(line for line in text.splitlines() if "set_viewport_size(" not in line)
        self.assertNotEqual(text, stripped, "that host never handed a canvas over => this counter-proof"
                                           " spins on nothing")
        stage = os.path.join(TMP, "no-canvas", "session_host.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stripped)
        found = canvas_problems(cli_source=stage)
        self.assertTrue(found, "a host that never hands a canvas over is still judged as fine")
        self.assertIn(stage, "\n".join(found))

    def test_the_counter_proof_a_session_that_invents_one_is_named(self):
        text = read(SESSION_SOURCE)
        anchor = "preview_(kPreviewExport), default_preview_(kPreviewExport) {"
        self.assertIn(anchor, text, "the session's constructor cannot be located any more")
        injected = text.replace(anchor, anchor + "\n    set_viewport_size(1280, 800);", 1)
        stage = os.path.join(TMP, "session-canvas", "app_session.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(injected)
        found = canvas_problems(session_source=stage)
        self.assertTrue(found, "a session that invents its own pair of pixels is still judged as fine")
        self.assertIn(stage, "\n".join(found))


if __name__ == "__main__":
    unittest.main(verbosity=2)
