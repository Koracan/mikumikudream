#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内那个产品**当宿主**：净化环境里由**包外**的一台客户端驱得动它（两族）。

  * 窗口那一台起来自带控制端口（票 15 的第三/第四项）：本机 socket 发一条 JSON 请求、收一条 JSON 响应；
  * 命令行那一份自己那条起会话的手势（票 07）：`--session start` / `--session stop`。

两族同形（净化环境、cwd 在包外、跑的是一份副本、起不来 / 连不上 / 被拒 = 红），共用同一套"复制到
包外 + 连那个端口 + 读那一行"的机器，所以住在一份里。样机的期望值只有一处读法（资产清单），那一份
住在 check_portable_window.py —— 窗口那一族与这一族读的是同一份事实。

这一份里的名字由 tools/check_portable.py（**唯一入口**）转发出去：判据与打包入口读的是
`check_portable` 这个名字下面的名字，不是文件 —— 所以「随包判据只有一份入口」这条性质在。
"""
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time

import process_identity
import portable_common as common

from check_portable_window import (
    WINDOW_PATH_MODEL, WINDOW_PATH_MOTION, fixture_facts, model_facts,
)


# ============================ 包内那个 GUI 的控制端口（票 15 的第三/第四项） ============================
#
# 这一族与 check_window_path 同形，但驱动的是**另一条缝**：包里的 GUI 起来就监听一个本机端口，
# 一个只用标准库 socket 的客户端发一条 JSON 请求（收一条 JSON 响应）。为什么它属于「包验收」：
# 窗口路径判的是"净化环境里点得动菜单"，端口判的是"净化环境里**外部工具真的驱得动**"——
# 用户拿到包之后第二个会做的事就是拿脚本连它。
#
# 三条纪律（与窗口路径同源，理由见上面那段）：
#   ① 净化环境：**剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_\* 变量**，cwd 在仓库外。
#      净化环境里没有 $MMDM_DATA_DIR，于是产品按「便携」那条路把数据根放在 **exe 旁边** ——
#      那是**包里**。所以判据跑的是**包的一份副本**（复制到仓库外的工作区），绝不改包本身：
#      偏好开关、端口文件与运行期目录全部落在那份副本里，判完删掉。
#   ② 端口号永远是**产品报的那个**：默认那一档**不带 flag**（新装 = 没有偏好文件 + 系统挑一个
#      空闲端口），判据从不假定某个固定端口是空的。注意那一行的 source 判的是「是谁决定的」：
#      带上 --port 0 时它变成 command-line，而「新装默认开」那一档要判的是 default。
#   ③ 跑不起来 / 连不上 / 请求被拒 ⇒ **红**（不是 skip）：这一族的整个意义就是"它真的能用"。

#: stdout 那一行 [PORT] 的形状（产品自己印的 key=value，判据按它读）。
PORT_LINE_RE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
#: 偏好开关那份文件 / 端口号那份文件（相对便携数据根；名字只在**判据**这一侧写一份，
#: 产品那一份是 src/gui/control_port.cpp 的 control_port_preference_file_name()）。
PORT_PREFERENCE_FILE = "control-port"
PORT_PUBLISHED_FILE = "control-port.json"
PORT_TIMEOUT = 180


def port_line_fields(line):
    """stdout 那一行 [PORT] -> {key: value}（双引号那一格原样留着，判据只比内容）。"""
    match = PORT_LINE_RE.match(str(line).strip())
    if match is None:
        return None
    fields = {}
    for piece in match.group("fields").split(" "):
        if "=" not in piece:
            continue
        key, _, value = piece.partition("=")
        fields[key] = value
    return fields


def copy_package_outside(root, work_root):
    """把一棵包树**复制**到仓库外的工作区里，返回那份副本的路径。

    为什么必须复制而不是就地跑：净化环境里没有 $MMDM_DATA_DIR，于是产品按「便携」那条路把
    数据根放在 exe 旁边 —— 也就是**包里**。就地跑会在包里写下 config/control-port.json 与
    config/control-port（偏好开关），那是判据**改了被它判的东西**（还顺手破坏逐字节可复现：
    多出来的运行期文件会进下一次 zip）。所以判据跑副本，判完删掉。
    """
    os.makedirs(work_root, exist_ok=True)
    copy = os.path.join(work_root, os.path.basename(os.path.abspath(root)))
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(os.path.abspath(root), copy)
    return copy


def ask_json_at(port, request, read_timeout=PORT_TIMEOUT):
    """一条请求一封答案：连上、发"紧凑 JSON + NUL"、**不半关**、读到 EOF（票 01 / ADR-0034）。

    半关只是端口接受的**另一种**结束方式：它会把这**条等待答案的连接送进"半关 + 空闲"那个
    会被环境按 120.0 s 拆掉的状态**，答案于是丢在传输里。请求的结束就是那个 NUL 字节。

    两份前端（界面层那台宿主 / 命令行那台宿主）走的是**同一个**线形状，所以这一个函数是判据这一侧
    的那一份实现（PackagedPort 与宿主那一族都引它）。
    """
    payload = json.dumps(request).encode("utf-8")
    sock = socket.create_connection(("127.0.0.1", port), timeout=read_timeout)
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        sock.close()
    return json.loads(b"".join(chunks).rstrip(b"\x00").decode("utf-8"))


class PackagedPort(object):
    """包内那个 GUI 在**净化环境**里跑起来的那一面：它的端口就是被驱动的那一面。

    它跑的是**包的一份副本**（见 copy_package_outside）：净化环境里数据根跟着 exe 走，
    判据必须能写偏好开关 / 端口文件而不碰包本身。cwd 在仓库外，也不在这棵副本里。
    """

    def __init__(self, copy_root, work_root, argv=None, preference=None, env=None,
                 timeout=PORT_TIMEOUT):
        self.root = os.path.abspath(copy_root)
        self.work = os.path.abspath(work_root)
        os.makedirs(self.work, exist_ok=True)
        #   便携数据根 = exe 旁边（净化环境里没有 $MMDM_DATA_DIR，产品走的就是这一条）。
        self.data = self.root
        if preference is not None:
            self.write_preference(preference)
        self.env = env if env is not None else common.purified_env()
        self.argv = list(argv if argv is not None else [])
        self.proc = subprocess.Popen(
            [os.path.join(self.root, common.GUI_PACKAGE_NAME)] + self.argv,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.work, env=self.env,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.port = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            fields = self._find_port_line()
            if fields is not None:
                if fields.get("listening") == "1":
                    self.port = int(fields.get("port", "0"))
                return
            if self.proc.poll() is not None:
                return
            time.sleep(0.05)

    # ---- 偏好开关与端口文件（都在那份副本的便携数据根里）----
    @property
    def preference_path(self):
        return os.path.join(self.data, "config", PORT_PREFERENCE_FILE)

    def write_preference(self, value):
        os.makedirs(os.path.dirname(self.preference_path), exist_ok=True)
        with open(self.preference_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value + "\n")

    @property
    def port_file(self):
        path = os.path.join(self.data, "config", PORT_PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError):
            return None

    # ---- 报出的那一行 ----
    @property
    def stdout_line(self):
        found = self._find_port_line()
        return found

    def blob(self):
        return "\n".join(self.lines)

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
                return fields
        return None

    # ---- 一次请求 ----
    def ask_json(self, request, read_timeout=PORT_TIMEOUT):
        """这个端口上的一条请求：线形状只有一份实现（见 ask_json_at）。"""
        return ask_json_at(self.port, request, read_timeout)

    @staticmethod
    def connect_refused(port, timeout=5):
        """连那个端口 ⇒ 必须是**看得见的**失败（抛 OSError），不是静默地把请求丢掉。"""
        probe = socket.socket()
        probe.settimeout(timeout)
        try:
            probe.connect(("127.0.0.1", port))
        except OSError:
            return True, "refused the connection"
        finally:
            probe.close()
        return False, "it connected: somebody is listening on that port"

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=30)
        except Exception:      # noqa: BLE001 —— 关掉自己起的进程，失败就硬杀
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=10)
        if self.proc.stdout is not None:
            #   关掉它自己起的那个管道（不关的话 unittest 会报 ResourceWarning，而那会让整跑的输出
            #   变脏 —— 判据自己的噪声不许盖住产品的结论）。
            try:
                self.proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


def check_control_port_in_purified_env(root, work_root=None, timeout=PORT_TIMEOUT):
    """票 15 净化环境里：包里那个 GUI 的控制端口**默认开**、连得上、跑得通一条请求。

    净化环境由 common.purified_env() 给（剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_* 变量），
    cwd 在仓库外，跑的是**包的一份副本**（净化环境里数据根跟着 exe 走，就地跑会改包）。
    **不带任何 flag**：那是"新装"那一档（没有偏好文件 ⇒ 默认开），端口号由系统挑一个空闲的。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = ["[INFO] control port: sanitized environment (PATH=%s; no MMDM_* at all); it runs a copy of the package and the criterion does not modify the package"
             % common.purified_env()["PATH"]]
    if not os.path.isfile(os.path.join(root, common.GUI_PACKAGE_NAME)):
        return 2, lines + ["[FAIL] control port: the package has no %s" % common.GUI_PACKAGE_NAME]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] control port: cannot create a working directory outside the package and outside the repository -- the premise of this criterion"
                               "is that both the cwd and the data root are outside the repository. Candidates tried: %s" % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] control port: the working directory %s is inside %s" % (work_root, inside[0])]
    port = None
    try:
        copy = copy_package_outside(root, work_root)
        with PackagedPort(copy, work_root, timeout=timeout) as session:
            reported = session.stdout_line or {}
            lines.append("[INFO] the control port line: %s" % (session.blob().splitlines()[:1] or ["(none)"])[0])
            ok = note(reported.get("listening") == "1",
                      "the port is on by default in the sanitized environment: %s" % json.dumps(reported, ensure_ascii=False)[:220],
                      "the port is not on in the sanitized environment (the preference switch has to default to on): %s"
                      % json.dumps(reported, ensure_ascii=False)[:220])
            ok &= note(reported.get("source") == "default",
                       "with no preference file source=default (a fresh install defaults to on): %r" % reported.get("source"),
                       "no preference file yet source=%r (it should be default)" % reported.get("source"))
            ok &= note(reported.get("address") == common.LOOPBACK_ADDRESS,
                       "it binds the loopback address: %r" % reported.get("address"),
                       "the bound address is not loopback: %r" % reported.get("address"))
            port = session.port
            ok &= note(isinstance(port, int) and port > 1,
                       "the port number is the one the product reported: %s" % port,
                       "that line did not report a connectable port number: %r" % reported.get("port"))
            published = session.port_file
            ok &= note(published is not None and int(published.get("port", 0)) == port,
                       "the %s in the portable data directory reports the same number: %s" % (PORT_PUBLISHED_FILE, port),
                       "the portable data directory has no %s (or the number does not match): %r" % (PORT_PUBLISHED_FILE, published))
            if isinstance(port, int) and port > 1:
                response = session.ask_json({"op": "status"})
                ok &= note(response.get("ok") is True and response.get("protocol") == common.PORT_PROTOCOL,
                           "one status request went through: protocol=%s ok=%s exit_code=%s"
                           % (response.get("protocol"), response.get("ok"), response.get("exit_code")),
                           "one status request did not go through: %s"
                           % json.dumps(response, ensure_ascii=False)[:220])
                ok &= note(int(response.get("port", 0)) == port,
                           "the port number in the response is the same as that line: %s" % port,
                           "the port number %r in the response and the %s on that line are not the same"
                           % (response.get("port"), port))
                refused = session.ask_json({"op": "run_operator",
                                            "operator": "no_such_operator_in_the_package_acceptance"})
                ok &= note(refused.get("refused") is True and refused.get("exit_code") == 2,
                           "an unknown operator is refused by name and the exit code is 2: %s"
                           % str(refused.get("refusal"))[:140],
                           "the unknown operator was not refused: %s" % json.dumps(refused, ensure_ascii=False)[:220])
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the control port is usable in the sanitized environment: on by default => connectable => one request goes through => the refusal carries an exit code")
    return 0, lines


def check_control_port_preference_off(root, work_root=None, timeout=PORT_TIMEOUT):
    """票 15 偏好开关写成 off 之后，净化环境里**连不上**，而那是**看得见**的失败（点名原因）。

    "看得见"判两样：① 那一行明说 listening=0 并点名是那份偏好文件；② 连那个端口真的被拒绝
    （抛 OSError，而不是静默把请求丢掉）。控制组：1 号端口本来就通，那一臂不许靠它成立。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = []
    if not os.path.isfile(os.path.join(root, common.GUI_PACKAGE_NAME)):
        return 2, ["[FAIL] control port: the package has no %s" % common.GUI_PACKAGE_NAME]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    control_refused, control_why = PackagedPort.connect_refused(1)
    note(control_refused, "control group: port 1 is unreachable to begin with (that arm does not rest on it)",
         "the control group broke down: port 1 actually connected (%s)" % control_why)

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] control port: cannot create a working directory outside the package and outside the repository: %s" % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    try:
        copy = copy_package_outside(root, work_root)
        #   先原样开一次（拿到产品挑的那个号，并证明那个号上**有人**在听），再在**同一棵副本**里
        #   把偏好开关写成 off 重开一次，断言那个号上**没有人在听** —— 于是"连不上"判的是产品，
        #   不是碰巧，也不是"那个号本来就不通"。
        with PackagedPort(copy, work_root, timeout=timeout) as on_session:
            taken = on_session.port
            ok = note(isinstance(taken, int) and taken > 1,
                      "positive control: opened as it is, the product reported a port number: %s" % taken,
                      "positive control: opening it as it is yields no connectable port number: %r" % (on_session.stdout_line or {}))
            listening_before, _why = (PackagedPort.connect_refused(taken)
                                      if isinstance(taken, int) and taken > 1 else (None, "no number"))
            ok &= note(listening_before is False,
                       "positive control: somebody really is listening on that port (so the failed connection below is the product behaviour): %s" % taken,
                       "the positive control broke down: nobody was listening on %s to begin with, so that arm judges nothing" % taken)
            on_session.close()
            #   正控那一次是我们**硬结束**的（terminate），产品没走到"窗口正常关掉时删掉它"那一步，
            #   于是它那份端口文件留在副本里。它是上一场的残留，不是这一场写的 ——
            #   "关着就不写端口文件"这一条要判的是**这一场**，所以先把这块残留删掉。
            stale = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
            if os.path.isfile(stale):
                os.remove(stale)
        off_session = PackagedPort(copy, work_root, preference="off", timeout=timeout)
        try:
            reported = off_session.stdout_line or {}
            note(reported.get("listening") == "0",
                 "after the preference switch is written as off that line says outright listening=0: %r" % reported.get("listening"),
                 "the preference switch says off while that line says the port is listening: %r" % json.dumps(reported, ensure_ascii=False)[:200])
            note(reported.get("source") == "preference",
                 "source=preference (it names that the preference file decided it): %r" % reported.get("source"),
                 "source=%r (it should be preference)" % reported.get("source"))
            reason = str(reported.get("reason", ""))
            note(PORT_PREFERENCE_FILE in reason,
                 "that line names the reason (%s): %s" % (PORT_PREFERENCE_FILE, reason[:140]),
                 "that line does not name which file decided it: reason=%r" % reason[:160])
            note(off_session.port_file is None,
                 "with the port off it wrote no %s (that would send a reader to connect to a port that does not exist)" % PORT_PUBLISHED_FILE,
                 "with the port off it still wrote %s: %r" % (PORT_PUBLISHED_FILE, off_session.port_file))
            if ok and isinstance(taken, int) and taken > 1:
                refused, why = PackagedPort.connect_refused(taken)
                note(refused,
                     "after the preference switch is off the connection to %s is refused (a visible failure, not a silent one): %s" % (taken, why),
                     "after the preference switch is off %s actually connected (%s)" % (taken, why))
        finally:
            off_session.close()
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the preference switch off is a **visible** failure: that line names the reason and nobody is listening on that port")
    return 0, lines


# ============================ 包内那个命令行程序当宿主（票 07） ============================
#
# 上面那一族驱动的是**窗口那一台**（GUI 起来自带端口）；这一族驱动的是**另一个入口**：解压出来的
# 那个命令行程序自己那条起会话的手势（`--session start` / `--session stop`）。为什么它也属于
# 「包验收」：用户拿到包之后常常**没有窗口也要一个会话**（脚本、外部 agent、自动化），而这条路要
# 成立得同时满足两件只有在这一层才判得了的事：
#
#   ① 那个 exe 在净化环境里自己就是一台宿主 —— 不依赖本机装的 Qt / Python（PATH 上什么都没有）；
#   ② 它的数据根是**包自己**那一份 —— 解压即用，不往 %LOCALAPPDATA% 里写（净化环境里没有
#      $MMDM_DATA_DIR，产品按「便携」那条路把数据放在 exe 旁边）。
#
# 三条纪律与上面两族同源：
#   * 净化环境（剥掉 PATH 上的 Qt 与 Python、清空全部 MMDM_*）、cwd 在包外、跑的是**包的一份副本**
#     （数据根跟着 exe 走 ⇒ 就地跑会在包里写下 config/control-port.json，那是判据改了它判的东西）；
#   * 期望值来自资产清单（assets/fixtures/manifest.json 的 counts.bones 与 sha256），不在这里手抄；
#   * 起不来 / 连不上 / 装载不了 / 收不掉 ⇒ **红**（不是 skip）：这条判据的整个意义就是"它真的能用"。
#
# 判的是**会话读数与端口状态**（不看像素、不截图，一个 mmdm_gui.exe 都不起）。

#: stdout 那一行 [SESSION] 的形状（产品自己印的 key=value；start / host / stop 三行同一个形状）。
SESSION_LINE_RE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
#: `--data-dir` 报出来的那个根（产品自己说的；判据拿它与那棵副本逐字比）。
DATA_ROOT_LINE_RE = re.compile(r"^\[INFO\] data root: (.+)$", re.M)
#: 这一族要起两个进程（start 一个、stop 一个，而宿主自己是第一个的子进程），界比上面两族宽一点。
HOST_PATH_TIMEOUT = 600
#: 判"那个端口还有人答应吗"的那一次连接：这台机器上连一个没人听的回环端口要 ~2 s 才回拒绝
#: （不是立刻 RST），所以界给宽一点 —— 那不是放宽判据，是"等一个看得见的拒绝"。
PORT_PROBE_TIMEOUT = 10
def packaged_script_problems(script, before_state, model, motion, brought, brought_motion, scrub):
    """那条脚本臂的判定：那一段 Python 真的跑了，而且它读的是**这一台自己那份会话**。-> [点名的行]

    纯函数（喂一份坏读数的人与正控读的是**同一个**判定）：每一条期望值都有自己的出处 —— 骨数与末帧
    来自资产清单，擦洗那一帧由末帧算出来，而"它看见的就是这条端口上那份会话"由这个函数里那三条
    对账（模型 / 动作 / 擦洗前后那一格）说。
    """
    problems = []
    if script.get("refused") is not False or as_count(script.get("exit_code")) != 0:
        problems.append("a run_script request did not run on the packaged host (exit_code=%r refused=%r): %s"
                        % (script.get("exit_code"), script.get("refused"),
                           one_line(json.dumps(script, ensure_ascii=False), 300)))
        return problems
    printed = printed_lines(script.get("text"))
    if as_count(printed.get("BONES")) != model["bones"]:
        problems.append("the script printed bones=%r while the asset manifest says %s: that script is not"
                        " reading this host's session" % (printed.get("BONES"), model["bones"]))
    if as_count(printed.get("END")) != int(motion["end_frame"]):
        problems.append("the script printed end_frame=%r while the asset manifest says %s for the motion this"
                        " criterion carried in" % (printed.get("END"), motion["end_frame"]))
    if os.path.normcase(str(printed.get("MODEL", ""))) != os.path.normcase(brought):
        problems.append("the script read the model %r while the criterion carried %s in: the script and this"
                        " criterion are not looking at the same session"
                        % (printed.get("MODEL", ""), brought))
    if os.path.normcase(str(printed.get("MOTION", ""))) != os.path.normcase(brought_motion):
        problems.append("the script read the motion %r while the criterion carried %s in: the script and this"
                        " criterion are not looking at the same session"
                        % (printed.get("MOTION", ""), brought_motion))
    if as_count(printed.get("FRAME")) != scrub:
        problems.append("the script printed frame=%r while the scrub this criterion computed (from the motion's"
                        " end frame) is %d" % (printed.get("FRAME"), scrub))
    if as_count(before_state.get("frame")) == scrub:
        problems.append("the reading taken over the port before that script ran already stood on frame %r, the"
                        " very frame the script scrubbed to: 'the script moved the cursor' would judge nothing"
                        % (before_state.get("frame"),))
    if not any("set_frame" in line for line in script.get("log") or []):
        problems.append("the run's own account slice does not name the action it ran (log=%r): nothing was"
                        " recorded about what that script did" % (script.get("log"),))
    return problems


def the_packaged_script(model, motion, scrub):
    """最后那条臂真的跑的那一段 Python：装载（模型 + 动作）-> 擦洗 -> 点名读数。

    每一格的期望值都有出处：骨数与末帧来自**资产自己的清单**（check_portable_window 那一份读法），
    擦洗到的那一帧由末帧算出来（与窗口那条路同一个算法），而"它读的是这一台自己那份会话"由随后
    同一条端口上的读数对账 —— 这一段脚本自己不去盘上读任何东西。
    """
    return ("import mmdm\n"
            "mmdm.invoke_operator('open_model', path=%r)['data']\n"
            "mmdm.invoke_operator('open_motion', path=%r)['data']\n"
            "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
            "answer = mmdm.invoke_operator('state')['data']\n"
            "print('BONES', answer['bones'])\n"
            "print('FRAME', answer['frame'])\n"
            "print('END', answer['end_frame'])\n"
            "print('MODEL', answer['model_path'])\n"
            "print('MOTION', answer['motion_path'])\n" % (model, motion, scrub))


def one_line(text, limit=400):
    """一行摘要：判词里贴多行输出会把别的读数挤掉，判据判了什么就看不见了。"""
    return " | ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def printed_lines(text):
    """一段脚本印出来的那些 'NAME value' 行 -> {NAME: value}（只读它自己印出来的那个形状）。"""
    found = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition(" ")
        if name.isupper():
            found[name] = value.strip()
    return found


def session_lines(blob):
    """那几行 [SESSION] ... -> [{"verb": ..., "fields": {...}, "raw": ...}]。

    fields 只按 "key=value" 切：reason 那一格带引号与空格，于是它会被切成几段 —— 判据一个字节都
    不读它（措辞只用来报，不用来判）。
    """
    found = []
    for line in (blob or "").splitlines():
        match = SESSION_LINE_RE.match(line.strip())
        if match is None:
            continue
        fields = {}
        for piece in match.group("fields").split(" "):
            if "=" not in piece:
                continue
            key, _, value = piece.partition("=")
            fields[key] = value
        found.append({"verb": match.group("verb"), "fields": fields, "raw": line.strip()})
    return found


def as_count(value):
    """那一格当一个计数读（JSON 里的数、那一行里那个数字串都收）；不是数就给 None ——
    "缺了这一格"与"它是 0"不是同一件事，而这个函数就是那个区别的那一处实现。
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def reported_data_root(blob):
    """`--data-dir` 报出来的那个根；找不到给 None（调用方按"它没说出来"处理，不猜）。"""
    match = DATA_ROOT_LINE_RE.search(blob or "")
    return match.group(1).strip() if match else None


def run_the_packaged_cli(exe, argv, cwd, env=None, timeout=HOST_PATH_TIMEOUT):
    """跑一次包里那个命令行程序（净化环境 + cwd 在包外）。-> (rc, stdout, stderr)"""
    try:
        proc = subprocess.run([exe] + list(argv), cwd=cwd,
                              env=env if env is not None else common.purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", "cannot run %r: %s" % ([exe] + list(argv), exc)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def collect_the_host(cli, work_root, host, timeout=PORT_TIMEOUT):
    """一条判据红了也不许在机器上留一台没人要的宿主：先礼（那条手势）后兵（**按身份**收）。

    后兵不许按裸 pid：宿主走掉之后那个号会被回收给别人，于是那一枪落在**别人刚起的**一个健康子
    进程上（这一族原来写的就是 `taskkill /F /PID <号>`）。这里只收**自己起的那个**：凭据记的是它
    自己的创建时间，收之前重开那个号核对、动手落在**同一个句柄**上 —— 那一份实现只有一处
    （tools/process_identity.py）。

    -> (结局, 一句理由)：只有 COLLECTED 才意味着**动了手**（其余三种都什么都没做），调用方把这句话
    原样报成一行读数。
    """
    run_the_packaged_cli(cli, ["--session", "stop"], work_root, timeout=timeout)
    return process_identity.collect(host)


def check_the_windowless_host_in_a_purified_env(root, work_root=None, fixtures=None,
                                                timeout=HOST_PATH_TIMEOUT):
    """票 07 净化环境里：解压出来的那个命令行程序**真的能当宿主**。

    整条路：`--session start`（后台宿主，终端立刻返回、印出端口与 pid）=> 经控制端口读一次**会话**
    （装载包外带进来的那个测试样机：装载前后那一块会话读数的差）=> `--session stop`（**不带端口号**：
    哪一台由数据根里那份端口文件说）=> 那个端口不再答应、那份文件不在了。

    -> (rc, [行])
    """
    root = os.path.abspath(root)
    lines = ["[INFO] the windowless host: sanitized environment (PATH=%s; no MMDM_* at all); cwd outside the package and outside the repository; it runs a copy of the package and the criterion does not modify the package"
             % common.purified_env()["PATH"]]

    def note(ok, good, bad):
        lines.append(("[OK] " + good) if ok else ("[FAIL] " + bad))
        return ok

    exe = os.path.join(root, common.CLI_PACKAGE_NAME)
    if not os.path.isfile(exe):
        return 2, lines + ["[FAIL] the windowless host: the package has no %s (that is the program this criterion drives)"
                           % common.CLI_PACKAGE_NAME]

    model, more = model_facts(fixtures=fixtures)
    lines += more
    if model is None:
        return 2, lines
    #   那条脚本臂还要**动作**那一份样机（装载 -> 擦洗 -> 点名读数里"擦洗"要一条真的活范围）：
    #   它的末帧与 sha256 同样只有一处读法（资产清单，与窗口那条路读的是同一份）。
    facts, more = fixture_facts(fixtures=fixtures)
    lines += more
    if facts is None:
        return 2, lines
    motion = facts[WINDOW_PATH_MOTION]

    made = work_root is None
    if made:
        work_root, tried = common.work_dir_outside(common.REPO_ROOT, root)
        if work_root is None:
            return 2, lines + ["[FAIL] the windowless host: cannot create a working directory outside the package and outside the repository -- the premise of this criterion is that the cwd and the data root are outside the repository. Candidates tried: %s"
                               % "; ".join(tried)]
    work_root = os.path.abspath(work_root)
    inside = [tree for tree in (common.REPO_ROOT, root) if common.is_inside(work_root, tree)]
    if inside:
        return 2, lines + ["[FAIL] the windowless host: the working directory %s is inside %s" % (work_root, inside[0])]

    copy = None
    cli = None
    host_port = None
    host_pid = None
    host_record = None
    raw = []
    try:
        copy = copy_package_outside(root, work_root)
        cli = os.path.join(copy, common.CLI_PACKAGE_NAME)
        inbox = os.path.join(work_root, "in")
        os.makedirs(inbox, exist_ok=True)
        brought = os.path.join(inbox, os.path.basename(model["path"]))
        shutil.copyfile(model["path"], brought)
        brought_motion = os.path.join(inbox, os.path.basename(motion["path"]))
        shutil.copyfile(motion["path"], brought_motion)
        #   擦洗到哪一帧：由**末帧**算出来（与窗口那条路同一个算法），保证它落在活范围里且不是装载后
        #   那一格 —— 于是"游标真的动了"是可判的。
        scrub = max(1, int(motion["end_frame"]) // 2)
        if scrub >= int(motion["end_frame"]):
            scrub = max(1, int(motion["end_frame"]) - 1)
        port_file = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
        lines.append("[INFO] the windowless host: working directory %s; the data root is the package's own copy (%s); the test model is carried in from outside the package (%d bones, sha256 %s)"
                     % (work_root, copy, model["bones"], model["sha256"][:12]))

        #  ① 数据根是**包自己**那一份 —— "解压即用"那句话在判据这一侧就是这个读数。
        rc, blob, err = run_the_packaged_cli(cli, ["--data-dir"], work_root, timeout=timeout)
        raw += [blob, err]
        reported = reported_data_root(blob)
        note(rc == 0 and reported is not None and os.path.normcase(reported) == os.path.normcase(copy),
             "the data root is the package's own (the program reports %s)" % reported,
             "the program (rc=%d) reports the data root %r while the copy of the package is %s -- a package whose data root is not its own is not 'unpack and use': %s"
             % (rc, reported, copy, one_line(err or blob)))

        #  ② `--session start`：后台宿主，终端立刻返回，印出端口与 pid。
        start_rc, start_out, start_err = run_the_packaged_cli(cli, ["--session", "start"], work_root,
                                                             timeout=timeout)
        raw += [start_out, start_err]
        starts = [entry for entry in session_lines(start_out) if entry["verb"] == "start"]
        start = starts[-1] if starts else None
        start_fields = (start or {}).get("fields") or {}
        host_port = as_count(start_fields.get("port"))
        host_pid = as_count(start_fields.get("pid"))
        #   收尾只收自己起的那一台：凭据说的是**它自己的创建时间**（在它自己的句柄上读到的），不是一个
        #   号 —— 那个号现在归谁，收尾那一侧说了不算。凭什么认为记下的那一刻那个号指的是它：start 那一
        #   行里的 pid 是**宿主自己**在它自己那根管子上印出来的（父进程原样转印，见
        #   src/cli/session_host.cpp 里 --session host 印的那一行）。它已经不在 ⇒ 记不下来（None）：
        #   没有可判的身份，收尾就什么都不做。
        host_record = (process_identity.of(
            host_pid, witness="the host printed this pid itself on its own pipe (the start line)")
            if host_pid else None)
        missing = [name for name in ("address", "port", "protocol", "pid", "authentication")
                   if name not in start_fields]
        started_ok = note(start_rc == 0 and start is not None and not missing,
                          "--session start started a host and printed its port and pid: %s"
                          % ((start or {}).get("raw", "")),
                          "--session start printed no usable start line (rc=%d, stdout=%r, stderr=%r, missing fields=%r):"
                          " the unpacked command line program cannot hold a session"
                          % (start_rc, one_line(start_out, 200), one_line(start_err, 300), missing))
        if start is not None:
            #   那一行在（哪怕它不完整）才逐格判它 —— 一行都没有的时候上面那一句已经点名了原因，
            #   再补两句"这一格是 None"只会把真正的读数挤掉。
            started_ok &= note(isinstance(host_port, int) and 1 <= host_port <= 65535
                               and isinstance(host_pid, int) and host_pid > 0
                               and start_fields.get("authentication") == "none",
                               "the printed port %s and pid %s are numbers, and the line says authentication=%s"
                               % (start_fields.get("port"), start_fields.get("pid"),
                                  start_fields.get("authentication")),
                               "the line does not carry a usable port/pid/authentication: %s"
                               % one_line(start.get("raw", "")))
            started_ok &= note(start_fields.get("protocol") == common.PORT_PROTOCOL
                               and start_fields.get("address") == common.LOOPBACK_ADDRESS,
                               "the line reports the protocol this port speaks (%s) on the loopback address"
                               % common.PORT_PROTOCOL,
                               "the line says protocol=%r address=%r while the wire speaks %s on %s"
                               % (start_fields.get("protocol"), start_fields.get("address"),
                                  common.PORT_PROTOCOL, common.LOOPBACK_ADDRESS))

        #  ③ 端口状态：那份文件与那一行说的是同一件事（"这个数据根上有没有宿主"读的就是它）。
        published = None
        if os.path.isfile(port_file):
            try:
                published = common.read_json(port_file)
            except (ValueError, OSError):
                published = None
        agrees = (isinstance(published, dict)
                  and str(published.get("port", "")) == str(host_port or "")
                  and str(published.get("pid", "")) == str(host_pid or "")
                  and published.get("protocol") == start_fields.get("protocol")
                  and published.get("address") == common.LOOPBACK_ADDRESS
                  and published.get("authentication") == "none")
        note(started_ok and agrees,
             "the data root publishes the host in %s and that file agrees with the printed line field by field"
             % PORT_PUBLISHED_FILE,
             "the data root does not publish the host in %s, or what it says is not what the line said: %r (line %s)"
             % (port_file, published, one_line((start or {}).get("raw", ""), 160)))

        if not started_ok or not host_port:
            lines.append("[FAIL] the windowless host: no host came up, so no reading could be taken over its port"
                         " (the raw run: %s)" % one_line(" / ".join(raw), 500))
        else:
            #  ④ 端口状态那条请求：**控制类**回答 —— 它自己那本账在 control 那一块，答案里没有会话读数。
            status = ask_json_at(host_port, {"op": "status"}, read_timeout=timeout)
            raw.append(json.dumps(status, ensure_ascii=False))
            note(status.get("ok") is True and status.get("protocol") == common.PORT_PROTOCOL,
                 "one status request went through: protocol=%s ok=%s exit_code=%s"
                 % (status.get("protocol"), status.get("ok"), status.get("exit_code")),
                 "one status request did not go through: %s"
                 % one_line(json.dumps(status, ensure_ascii=False), 220))
            note(as_count(status.get("port")) == host_port and as_count(status.get("pid")) == host_pid,
                 "the port status reports the same port %s and pid %s the start line printed" % (host_port, host_pid),
                 "the port status reports port=%r pid=%r while the start line printed %s / %s"
                 % (status.get("port"), status.get("pid"), host_port, host_pid))
            note("state" not in status and isinstance(status.get("control"), dict),
                 "the status answer is a control-class answer: it carries the port's own account and no session readings",
                 "the status answer carries something else (%s): a control-class answer reads no session"
                 % one_line(json.dumps(sorted(status), ensure_ascii=False), 200))

            #  ⑤ 会话读数：装载那个测试样机**之前**这一格是空的，装载**之后**它按资产清单说的那个数
            #     非空 —— 差分就是"真的把它装进会话了"，不是"那条请求答应了"。
            before = ask_json_at(host_port, {"op": "run_operator", "operator": "state",
                                             "context": "invoke"}, read_timeout=timeout)
            raw.append(json.dumps(before, ensure_ascii=False))
            before_state = before.get("state") if isinstance(before.get("state"), dict) else {}
            note(before.get("ok") is True and bool(before_state),
                 "the session can be read over the port before anything is loaded: has_session=%s has_model=%s bones=%s"
                 % (before_state.get("has_session"), before_state.get("has_model"), before_state.get("bones")),
                 "the session readings cannot be read over the port (ok=%r state=%r): %s"
                 % (before.get("ok"), before.get("state"), one_line(json.dumps(before, ensure_ascii=False), 220)))
            note(before_state.get("has_model") is False and as_count(before_state.get("bones")) == 0,
                 "nothing is loaded in that reading yet (has_model=false, bones=0): the loading reading below has a baseline",
                 "the reading taken **before** the model was carried in already says has_model=%r bones=%r: the loading reading below would judge nothing"
                 % (before_state.get("has_model"), before_state.get("bones")))

            opened = ask_json_at(host_port, {"op": "run_operator", "operator": "open_model",
                                             "params": {"path": brought}, "context": "invoke"},
                                 read_timeout=timeout)
            raw.append(json.dumps(opened, ensure_ascii=False))
            note(opened.get("ok") is True and opened.get("exit_code") == 0,
                 "the test model carried in from outside the package was loaded: %s"
                 % one_line(opened.get("text", ""), 200),
                 "loading the test model was not green (ok=%r exit_code=%r refused=%r): %s"
                 % (opened.get("ok"), opened.get("exit_code"), opened.get("refused"),
                    one_line(json.dumps(opened, ensure_ascii=False), 300)))

            after = ask_json_at(host_port, {"op": "run_operator", "operator": "state",
                                            "context": "invoke"}, read_timeout=timeout)
            raw.append(json.dumps(after, ensure_ascii=False))
            after_state = after.get("state") if isinstance(after.get("state"), dict) else {}
            note(after_state.get("has_model") is True and as_count(after_state.get("bones")) == model["bones"],
                 "reading the session over the port now says the model is in it: has_model=true, bones=%s"
                 " (the count the asset manifest gives)" % model["bones"],
                 "the session reading after the load says has_model=%r bones=%r while the manifest says %s bones:"
                 " that model is not really in that session"
                 % (after_state.get("has_model"), after_state.get("bones"), model["bones"]))
            note(os.path.normcase(str(after_state.get("model_path", ""))) == os.path.normcase(brought),
                 "the session names the very file that was carried in from outside the package (%s)" % brought,
                 "the session names %r as its model while the criterion carried %s in: that is not the file this run fed it"
                 % (after_state.get("model_path"), brought))

            #  ⑤b 这条路里真的跑得动一条**脚本**：那一段 Python 装载（模型 + 动作）-> 擦洗 -> 点名读数，
            #     它看见的是**这一台自己那份会话**。读数取自它自己印出来的那几行，再拿**同一条端口**先
            #     后读回来的会话状态对一遍：装载那两格（骨数 / 末帧）有资产清单当出处，擦洗落在末帧算
            #     出来的那一帧上、而脚本跑之前端口读到的是**另一格**（所以"游标真的动了"不是空话）。
            before_script = ask_json_at(host_port, {"op": "run_operator", "operator": "state",
                                                    "context": "invoke"}, read_timeout=timeout)
            raw.append(json.dumps(before_script, ensure_ascii=False))
            before_script_state = (before_script.get("state")
                                   if isinstance(before_script.get("state"), dict) else {})
            script = ask_json_at(host_port,
                                 {"op": "run_script",
                                  "script": the_packaged_script(brought, brought_motion, scrub)},
                                 read_timeout=timeout)
            raw.append(json.dumps(script, ensure_ascii=False))
            printed = printed_lines(script.get("text"))
            lines.append("[INFO] the script this host ran (load model + motion => scrub to frame %d => read the"
                         " session): its own reading says BONES=%s FRAME=%s END=%s"
                         % (scrub, printed.get("BONES"), printed.get("FRAME"), printed.get("END")))
            problems = packaged_script_problems(script, before_script_state, model, motion, brought,
                                               brought_motion, scrub)
            note(not problems,
                 "the packaged command line program ran a script over that same port, and that script's own"
                 " reading is this host's session (bones %s and end frame %s from the asset manifest, cursor"
                 " scrubbed to frame %d, and the port stood on frame %s before it ran)"
                 % (model["bones"], motion["end_frame"], scrub, before_script_state.get("frame")),
                 " | ".join(problems))

        #  ⑥ 把它收掉：那条手势**不带端口号**（哪一台由数据根里那份端口文件说）。
        stop_rc, stop_out, stop_err = run_the_packaged_cli(cli, ["--session", "stop"], work_root,
                                                          timeout=timeout)
        raw += [stop_out, stop_err]
        stops = [entry for entry in session_lines(stop_out) if entry["verb"] == "stop"]
        stop = stops[-1] if stops else None
        stop_fields = (stop or {}).get("fields") or {}
        note(stop_rc == 0 and stop is not None and stop_fields.get("exit_code") == "0",
             "--session stop took that host down without being told a port number (it names port=%s)"
             % stop_fields.get("port"),
             "--session stop is not green (rc=%d, stdout=%r, stderr=%r): the host this data root published was not taken down"
             % (stop_rc, one_line(stop_out, 200), one_line(stop_err, 300)))
        note(isinstance(host_port, int) and str(stop_fields.get("port", "")) == str(host_port),
             "the stop line names the port the start line printed (%s): both read the same file" % host_port,
             "the stop line names port=%r while the start line printed %r" % (stop_fields.get("port"), host_port))
        #   它真的走了：那个端口不再答应（这一次连接必须**看得见地失败**），那份文件也不在了。
        #   控制组：上面那几条请求都连在**同一个**端口上 —— 所以"连不上"这次是一个变化，不是碰巧，
        #   也不是"那个端口本来就不通"。
        if host_port:
            refused, why = PackagedPort.connect_refused(host_port, timeout=PORT_PROBE_TIMEOUT)
            note(refused, "after that gesture nobody is listening on 127.0.0.1:%s any more (%s)" % (host_port, why),
                 "127.0.0.1:%s still answers after --session stop (%s): the host did not go down" % (host_port, why))
            note(not os.path.isfile(port_file),
                 "the host left no %s behind on its way out" % PORT_PUBLISHED_FILE,
                 "the host is gone and %s is still there: a stale file sends the next reader to a port that no longer exists"
                 % port_file)

        #  ⑦ 这一跑一个字节都没从仓库里读（cwd 在包外，输入是从包外带进去的那一份）。
        joined = "\n".join(raw).replace("\\", "/")
        note(common.REPO_ROOT.replace("\\", "/") not in joined,
             "nothing in this run names the repository: the host, the inputs and the data root are all outside it",
             "a repository path shows up in what this run said => it read something out of the repository")
    finally:
        if cli is not None:
            outcome, why = collect_the_host(cli, work_root, host_record, timeout=timeout)
            lines.append("[INFO] the close-out of the windowless host: %s (%s)" % (outcome, why))
        if made:
            shutil.rmtree(work_root, ignore_errors=True)

    rc = 2 if any(line.startswith("[FAIL]") for line in lines) else 0
    if rc == 0:
        lines.append("[OK] the unpacked command line program is a host in the sanitized environment: --session start"
                     " => the port file and the wire agree => the session readings (a model carried in from outside"
                     " is really in it) => --session stop takes it down and leaves nothing behind")
    return rc, lines
