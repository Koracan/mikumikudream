#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""宿主的生死与可见性：一份数据根上至多一台，收得掉，退出时不留文件（票 06）。

判的是什么（每一条读数都取自一次**真的起 / 真的问 / 真的收**）：

* **至多一台**：同一个数据根上第二次 '--session start' **具名拒绝**（rc=2、stdout 一个字都没有），
  那句里报出的端口与 pid 就是第一台**正在用**的那两个，而第一台照旧活着。对照臂：那台走了之后，
  同一个数据根上再起一台**成功** —— 所以上面那条拒绝不是"这条手势总是拒绝"。
* **同一瞬间发两次也一样**：两条同时发起时读出来**恰好一台**在服务这份数据根（另一条要么被具名
  拒绝、要么父进程那趟"什么都没发生"并把子进程收掉），而那份文件写的**正是**真的在服务的那一台。
  这一条判定它的那一轮把"两个子进程都在看过没人之后才去写那一份文件"这个局面**按构造**开出来
  （$MMDM_SESSION_HOST_CLAIM_HOLD），所以它不是靠撞时间差。
* **一份数据根只有一个报出点**：那一份端口文件（数据根里 config 下那一份）就是"这里有一台宿主"
  这件事的报出点；起的时候它在、写着这一台的端口与 pid，收掉之后它不在。而**仓库里没有新文件**：
  git status --porcelain 在一轮起-收前后逐字相同。
* **不带端口号也停得掉**：停的是"这个数据根上那一台"（它自己写下的那份文件说的）；没有那一台时
  点名说清"没有什么被问过"。
* **陈旧的那一份**：按"连一次问答"判活（收得到一封报着本方协议号的端口状态才算活着）之后清掉并
  点名 —— 不是看时间戳、不是猜；而**还活着**的那一份一个字节都不许动。读不回来的那一份（不是一份
  带端口号的 JSON 对象）**具名拒绝**并留在原处：猜它是谁的，猜错的代价是别人的可见性。
* **退出时清队列**：让宿主退的那一条请求**绕开**队列（它本来就不排队），把每条排队的请求各回一句
  具名拒绝（每句点名它等的是谁）、中断正在跑的那条，然后宿主退出 —— 而**正在跑的那条自己的答案
  照样送到**（它那条请求的读写契约一个字都没改）。
* **kill 一个字没改**（同一条语义的对照臂）：同一条长活在跑、同样两条排队的请求，kill 清队列时那
  一句话与退出那条**同形**（原因半句不同），而**宿主留下来**（kill 只杀那一条，不带走这一台）。

不判什么：

* 起 / 问 / 收整条路、"这台宿主不是 Qt 程序"、库图：tests/test_133_the_first_windowless_host.py 判；
* 会话那一面（装模型 / 擦洗 / 编辑 / 撤销 / 导出）：tests/test_135_the_windowless_host_edits.py 判；
* 控制端口那一族的全部形状（信封、按需块、限额、kill 的读写契约、排队读数）：tests/test_92 判 ——
  这里只在**没有窗口**的那台宿主上把 kill 当对照臂用一次，不重判它那一族；
* 措辞：那些话只用来报（这里判的是"点没点名""说没说清什么都没做"，不是逐字相同）。

**一条臂一份数据根**：这一票的契约就是"一份数据根上至多一台宿主"，所以每一条真的起宿主的臂自己
拿一份（$MMDM_DATA_DIR 指到 build/test-tmp 下它自己那个目录，起之前先清空）。这不是绕开那条
契约 —— 两条臂共用一份根时，第二条"起会话"会被**具名拒绝**，而那是契约本身。

# 不写 WINDOW-MODULE：本模块只起 mmdm.exe（一次窗口冷启都不占），所以它进默认的快档。
"""
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from run_all import block  # noqa: E402 —— 块声明的唯一入口（ADR-0027：声明住在模块源码里）
import tmp_root  # noqa: E402 —— 本模块的临时落点（build/test-tmp/，只有这一处实现）
#   四条读数的实现只有一份（都在 test_133 那一侧）：一条请求一封答案的形状、那个端口还答不答应、
#   那个进程还在不在、以及那些 [SESSION] 行的形状。这里只 import **函数**（TestCase 类不进这里：
#   unittest 的收集器按模块里的类走，把它 import 进来会把那一族的用例收第二遍）。
import process_identity  # noqa: E402 —— 收尾那一条路（按身份收；只有那一处实现）
from test_133_the_first_windowless_host import (  # noqa: E402
    await_gone, exchange, fold, free_port, port_answers, process_image_name, session_lines)

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t136-host-life")

#: 宿主报出自己那一份文件（相对数据根；产品那份声明里那个名字）。
PORT_FILE_NAME = "control-port.json"
#: 那条长活跑多少帧（纯 FK 的 bake）：它要比一次判据的往返长，也要短到 stop 那个界（10 s）之内。
#: 实测 ~2.1 s 一次（本机）；判据不判它多久，只判"它还在跑的时候"。
LONG_FRAMES = "200000"
#: 等那条长活真的在跑、后面真的排上了两条的界（秒）。等的是**宿主自己报的**那两格，不是猜时间。
QUEUE_SETTLE_SECONDS = 20.0


def environment(**overrides):
    """一次调用的环境：**不继承**跑它那台机器上的那些注入与数据目录（每一格点名给或不给）。"""
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT", "MMDM_CONTROL_PORT_SEND_FAULT",
                 "MMDM_CONTROL_PORT_MODAL", "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM",
                 "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None, timeout=300):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def a_data_root(label):
    """这一条臂自己的数据根（这一票的契约里那个"一个数据根"就是它）。每次从**空的**一份开始。"""
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def published_file(data):
    """那一台宿主报出自己那份文件：<数据根>/config/control-port.json。

    拼法照**产品那一侧**（数据根那一节是它自己那个，后面两节由它拼上 '/'）。判词要拿它与产品报出
    来的那一句对得上，所以这里逐字照它的拼法。
    """
    return data + "/config/" + PORT_FILE_NAME


def read_file(path):
    """一份文件的文本（判据读的是**盘上那一份**，不是产品自报的一句话）。"""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def files_in(data):
    """那个数据根里的**文件**（相对路径，'/' 分隔；目录不算 —— 它是数据根本身的形状）。"""
    found = []
    for base, _dirs, names in os.walk(data):
        for name in names:
            found.append(os.path.relpath(os.path.join(base, name), data).replace(os.sep, "/"))
    return sorted(found)


def repository_state():
    """这个仓库此刻的账（git status --porcelain 逐行）。"""
    proc = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT)
    return [line for line in proc.stdout.splitlines() if line.strip()]


def a_protocol():
    """这个端口该报的那个协议号：读**产品自己那份机读出口**（不在这里手抄一个版本号）。"""
    proc = run_mmdm("--api-json", env=environment(), timeout=300)
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)["control_port"]["protocol"]


def a_port_file(data, port, pid, spaced=False):
    """判据自己造一份**陈旧**的端口文件（形状与产品那一份相同；spaced 那一档故意多几个空格）。

    它写的是"曾经有一台宿主在这里"：端口号指向一个谁都没听着的端口。造它的地方只有这一处。
    """
    body = {"address": "127.0.0.1", "port": port, "protocol": a_protocol(), "pid": str(pid),
            "authentication": "none", "limits": {}}
    path = published_file(data)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body, ensure_ascii=False,
                                separators=None if spaced else (",", ":")))
    return path


class Host(object):
    """这一跑那一台宿主：端口与 pid 来自父进程印出来的那一行（不是判据猜的）。"""

    def __init__(self, data, port, pid):
        self.data = data
        self.port = port
        self.pid = pid
        #   收尾只收自己起的那一台：凭据 = 那个号 + **它自己的创建时间**（在它自己的句柄上读到的）。
        #   这一行里的 pid 是宿主自己在它自己那根管子上报出来的（父进程原样转印）。
        self.identity = process_identity.of(
            pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def ask(self, request):
        """一条请求一封答案（那个形状的实现住在 test_133 那一侧）。"""
        return exchange(self.port, json.dumps(request).encode("utf-8"))

    def alive(self):
        return process_image_name(self.pid) != ""


class Talker(object):
    """一条**自己掌握发送时刻**的连接：排队那几条要先发出去、晚一点再读答案。

    请求以 NUL 结尾、客户端**不半关**（与仓里那套客户端同形）。它**不设读超时**：真正的出口是
    那条活跑完（或宿主退出时把它清掉），不是超时。
    """

    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=300)

    def send(self, request):
        self.sock.sendall(json.dumps(request).encode("utf-8") + b"\x00")

    def read(self):
        chunks = []
        while True:
            got = self.sock.recv(65536)
            if not got:
                break
            chunks.append(got)
            if b"\x00" in got:
                break
        body = b"".join(chunks).split(b"\x00")[0]
        return json.loads(body.decode("utf-8")) if body else None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def start_a_host(data, env=None, timeout=300):
    """起一台 -> Host；父进程没有印出那一行就当场失败（那一行就是这几十条读数的来源）。"""
    env = environment(MMDM_DATA_DIR=data) if env is None else env
    proc = run_mmdm("--session", "start", env=env, timeout=timeout)
    lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
    if proc.returncode != 0 or not lines:
        raise AssertionError("--session start did not report a host in %s (rc=%d): stdout=%r stderr=%r"
                             % (data, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    fields = lines[-1]["fields"]
    return Host(data, int(fields["port"]), int(fields["pid"]))


def stop_the_host(data, env=None, timeout=300):
    return run_mmdm("--session", "stop", env=environment(MMDM_DATA_DIR=data) if env is None else env,
                    timeout=timeout)


@contextlib.contextmanager
def a_host(data, env=None):
    """起一台、用它、无论如何收掉它（一条判据红了不该在机器上留一台没人要的宿主）。"""
    host = start_a_host(data, env=env)
    try:
        yield host
    finally:
        try:
            stop_the_host(data, env=env, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass
        if host.alive():
            process_identity.collect(host.identity)
            await_gone(host.pid)


def the_long_request(data):
    """那条占住宿主那条线程的长活：一次真的 bake（纯 FK，20 万帧）。"""
    return {"op": "run_operator", "operator": "bake",
            "params": {"model": MODEL, "motion": MOTION, "output-dir": os.path.join(data, "bake"),
                       "physics": "0", "end": LONG_FRAMES}}


def queue_readings(host):
    """宿主自己报的两格：此刻在跑的是哪一条、队里还排着几条（判据不猜时间）。"""
    answer = host.ask({"op": "status"})
    control = answer.get("control") or {}
    return (control.get("running") or {}).get("op"), int((answer.get("queue") or {}).get("depth", 0))


def wait_until_the_long_one_runs_with_two_waiting(host):
    """等那条长活真的在跑、而且后面真的排上了两条 —— 两格读数都取自端口自己报的答案。

    长活那一条走它自己那条连接（调用方已经发出去了），两条普通的请求在这里各发一条；
    等的是 control.running 点了名、queue.depth 到了 2（不是"睡一会儿大概就好了"）。
    """
    queued = []
    deadline = time.time() + QUEUE_SETTLE_SECONDS
    try:
        while time.time() < deadline:
            time.sleep(0.05)
            running_op, _depth = queue_readings(host)
            if running_op != "run_operator":
                continue
            while len(queued) < 2:
                talker = Talker(host.port)
                talker.send({"op": "run_operator",
                             "operator": "version" if not queued else "state"})
                queued.append(talker)
            running_op, depth = queue_readings(host)
            if running_op == "run_operator" and depth >= len(queued):
                return queued
        raise AssertionError("the long request never left %d request(s) waiting in the queue; the "
                             "reading is the port's own control.running / queue.depth: %s"
                             % (len(queued), fold(json.dumps(queue_readings(host)))))
    except BaseException:
        for talker in queued:
            talker.close()
        raise


# ============================ 那几条判词（纯函数：反证喂的就是它们） ============================


def already_serving_problems(proc, port, pid):
    """「第二次发起被具名拒绝」那几样：rc=2 / stdout 一个字节都没有 / 点名端口与 pid / 什么都没做。"""
    problems = []
    if proc.returncode != 2:
        problems.append("the second start reported rc=%r (a refusal is 2): stdout=%r stderr=%r"
                        % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    if proc.stdout.strip():
        problems.append("the second start printed %r on stdout although nothing happened"
                        % fold(proc.stdout))
    if str(port) not in (proc.stderr or ""):
        problems.append("the refusal does not name the port %s the first host is using: %s"
                        % (port, fold(proc.stderr)))
    if str(pid) not in (proc.stderr or ""):
        problems.append("the refusal does not name the pid %s the first host is using: %s"
                        % (pid, fold(proc.stderr)))
    if "nothing was done" not in (proc.stderr or ""):
        problems.append("the refusal does not say that nothing was done: %s" % fold(proc.stderr))
    return problems


def leftovers_problems(before, after, root_while_up, root_after):
    """起-收一轮前后：仓库里没有新文件，而数据根里只多了那一份端口文件。空 = 一致。"""
    problems = []
    added = [line for line in after if line not in before]
    if added:
        problems.append("a start-stop round added %r to this repository's status" % added)
    expected = ["config/" + PORT_FILE_NAME]
    if root_while_up != expected:
        problems.append("while the host was up its data root held %r (expected exactly %r: that file is "
                        "the one thing a background host writes)" % (root_while_up, expected))
    if root_after:
        problems.append("after the host went down its data root still held %r" % root_after)
    return problems


def cleared_refusal_problems(answer, victim_op):
    """「每条排队的请求各回一句具名拒绝」那一句该有的几样。空 = 合格。"""
    if answer is None:
        return ["that queued request got no answer at all"]
    problems = []
    if answer.get("refused") is not True:
        problems.append("the queued request was not refused: refused=%r exit_code=%r"
                        % (answer.get("refused"), answer.get("exit_code")))
    if answer.get("exit_code") != 2:
        problems.append("a refusal is 2, got exit_code=%r" % answer.get("exit_code"))
    line = answer.get("refusal") or ""
    if "nothing was done" not in line:
        problems.append("the refusal does not say that nothing was done: %r" % line)
    if victim_op not in line:
        problems.append("the refusal does not name what it was waiting behind (%r): %r"
                        % (victim_op, line))
    return problems


def stale_problems(proc, data, port, pid, removed):
    """「陈旧那一份被点名清掉」那几样。空 = 合格。"""
    problems = []
    if proc.returncode != 2:
        problems.append("the gesture reported rc=%r (nothing was done, so a refusal is 2)"
                        % proc.returncode)
    text = proc.stderr or ""
    if str(port) not in text or str(pid) not in text:
        problems.append("the line does not name the port %s and the pid %s that stale file held: %s"
                        % (port, pid, fold(text)))
    if "nothing was done" not in text:
        problems.append("the refusal does not say that nothing was done: %s" % fold(text))
    if (proc.stdout or "").strip():
        problems.append("the gesture printed %r on stdout although nothing was done"
                        % fold(proc.stdout))
    if removed and os.path.exists(published_file(data)):
        problems.append("that stale file is still there after the gesture said it removed it: %s"
                        % published_file(data))
    return problems


def one_host_problems(results, port, pid, body):
    """「同一瞬间发两次发起」的结局那几样（空 = 合格）。

    * results 是那两条发起各自的 (rc, stdout, stderr)；
    * port / pid 是**报出宿主**的那一条印出来的两个数（起成那一行的读数）；
    * body 是盘上那一份端口文件（None = 那里没有文件）。

    判的是：恰好一条报了宿主、恰好一条被具名拒绝（rc=2、stdout 一个字节都没有、点名那一台的端口
    与 pid、并说清什么都没做），而那份文件写的**正是**报出来的那一台（否则先起的那一台谁也找不到）。
    """
    problems = []
    codes = [item[0] for item in results]
    started = [item for item in results if item[0] == 0]
    refused = [item for item in results if item[0] != 0]
    if len(started) != 1:
        problems.append("%d of the two starts reported a host (rc=%r): two hosts on one data root is "
                        "exactly what this contract forbids" % (len(started), codes))
    if len(refused) != 1:
        problems.append("%d of the two starts was refused (rc=%r): one of them has to lose"
                        % (len(refused), codes))
    for rc, out, err in refused:
        if rc != 2:
            problems.append("the start that lost reported rc=%r (nothing was done, so a refusal is 2)"
                            % rc)
        if (out or "").strip():
            problems.append("the start that lost printed %r on stdout although nothing happened"
                            % fold(out))
        if str(port) not in (err or "") or str(pid) not in (err or ""):
            problems.append("its refusal does not name the host that won (port=%s pid=%s): %s"
                            % (port, pid, fold(err)))
        if "nothing was done" not in (err or ""):
            problems.append("its refusal does not say that nothing was done: %s" % fold(err))
    if body is None:
        problems.append("the data root has no port file although a host reported it was up")
    else:
        if '"port":%d' % port not in body:
            problems.append("the port file does not name the port %d of the host that reported it was "
                            "up: %r" % (port, body))
        if '"pid":"%d"' % pid not in body:
            problems.append("the port file does not name the pid %d of the host that reported it was "
                            "up: %r" % (pid, body))
    return problems


# ============================ 一、一份数据根上至多一台 ============================


class TheSecondStartTest(unittest.TestCase):
    """同一个数据根上至多一台后台宿主：第二次发起**具名拒绝**并报出已有宿主的端口与 pid。"""

    def test_the_second_start_is_refused_and_names_the_host_that_is_running(self):
        data = a_data_root("one-per-root")
        host = start_a_host(data)
        try:
            second = run_mmdm("--session", "start", env=environment(MMDM_DATA_DIR=data), timeout=300)
            problems = already_serving_problems(second, host.port, host.pid)
            self.assertEqual(problems, [], "\n".join(problems))
            #   它一个字节都没动那一份文件，也没动那一台：起点是"第一台照旧活着"。
            body = read_file(published_file(data))
            self.assertIn('"port":%d' % host.port, body,
                          "the refused start rewrote the port file: %r" % body)
            self.assertIn('"pid":"%d"' % host.pid, body,
                          "the refused start rewrote the port file: %r" % body)
            self.assertTrue(host.alive(),
                            "pid %d is gone although the second start was refused" % host.pid)
            self.assertTrue(port_answers(host.port),
                            "127.0.0.1:%d stopped answering although the second start was refused"
                            % host.port)
            self.assertEqual(int(host.ask({"op": "status"}).get("port", 0)), host.port,
                             "the host that is still up does not answer its own status")
        finally:
            stop_the_host(data, timeout=120)
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)


    def test_two_starts_at_the_very_same_moment_leave_exactly_one_host(self):
        """同一瞬间发两次：这份数据根上**恰好一台**在服务。

        两轮。一轮是"就那样同时发"（撞不撞得上要看两个进程启动的时间差）；一轮把那个窗口**按构造**
        开出来（$MMDM_SESSION_HOST_CLAIM_HOLD：两个子进程都在看过"这里没有别人"之后才各自去写那一份
        文件）—— 第一轮与它结论一致，但只有这一轮能保证两个子进程**真的**同时走到那一步。
        读数三样都要对得上：那条起成的一行、盘上那一份文件、以及真的在这份数据根上答话的那一台。
        """
        for label, extra in (("as they come", {}), ("with the claim held open",
                                                    {"MMDM_SESSION_HOST_CLAIM_HOLD": "800"})):
            with self.subTest(round=label):
                data = a_data_root("two-at-once-%s" % label.split()[0])
                env = environment(MMDM_DATA_DIR=data, **extra)
                procs = [subprocess.Popen([MMDM, "--session", "start"], cwd=ROOT, env=env,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                          encoding="utf-8", errors="replace") for _ in range(2)]
                results = []
                try:
                    for proc in procs:
                        out, err = proc.communicate(timeout=300)
                        results.append((proc.returncode, out, err))
                    winners = [line for _rc, out, _err in results for line in session_lines(out)
                               if line["verb"] == "start"]
                    self.assertEqual(len(winners), 1,
                                     "the two simultaneous starts printed %d 'started a host' lines "
                                     "(rc=%r): %s" % (len(winners), [item[0] for item in results],
                                                      fold(" / ".join(err for _rc, _out, err in results))))
                    port = int(winners[0]["fields"]["port"])
                    pid = int(winners[0]["fields"]["pid"])
                    body = read_file(published_file(data)) if os.path.isfile(published_file(data)) else None
                    problems = one_host_problems(results, port, pid, body)
                    self.assertEqual(problems, [], "\n".join(problems))
                    #   报出来的那一台**真的**在这份数据根上服务：它答得出自己的读数，报的就是那两个数。
                    answer = exchange(port, json.dumps({"op": "status"}).encode("utf-8"))
                    self.assertEqual(int(answer.get("port", 0)), port,
                                     "the host that reported port=%d does not answer on it: %r"
                                     % (port, fold(json.dumps(answer))))
                    self.assertEqual(int(answer.get("pid", 0)), pid,
                                     "the host that reported pid=%d is not the one answering: %r"
                                     % (pid, fold(json.dumps(answer))))
                    #   收掉它：这一份数据根上于是没有第二台还答得出来（那份文件也一起收掉）。
                    stopped = stop_the_host(data, timeout=120)
                    self.assertEqual(stopped.returncode, 0,
                                     "--session stop after that race is not green: rc=%d stdout=%r "
                                     "stderr=%r" % (stopped.returncode, fold(stopped.stdout),
                                                    fold(stopped.stderr)))
                    self.assertTrue(await_gone(pid, seconds=15),
                                    "pid %d is still in the process list after --session stop" % pid)
                    self.assertFalse(os.path.exists(published_file(data)),
                                     "that round left %s behind" % published_file(data))
                finally:
                    for proc in procs:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait(timeout=30)
                    #   一条判据红了也不在这台机器上留一台没人要的宿主：报出过宿主的每一条都收掉
                    #   （正常只有一条；红的那一轮才会有第二条）。
                    for _rc, out, _err in results:
                        for line in session_lines(out):
                            if line["verb"] != "start":
                                continue
                            their_pid = int(line["fields"]["pid"])
                            if process_image_name(their_pid):
                                #   这一台是**赢的那一轮**报出来的（这一跑不是它起的）：凭据在这里现取
                                #   （它自己那一行说出的号 + 它自己的创建时间），再按身份收。
                                process_identity.collect(process_identity.of(
                                    their_pid,
                                    witness="the start line of the host that won this data root"))
                                await_gone(their_pid)
                    stop_the_host(data, timeout=120)

    def test_two_starts_that_both_won_go_red(self):
        """反证：同一处判定喂"两条都报了宿主"（那次并发真的破了）必须红并点名；喂一份写着别人的
        文件、或者根本没有文件，也必须红。"""
        winner = (0, "[SESSION] start address=127.0.0.1 port=1234 protocol=p pid=11 authentication=none\n",
                  "")
        loser = (2, "",
                 "[FAIL] --session start: the host process 22 exited before it published its port "
                 "(nothing was done)\n[FAIL] --session host: a host is already serving this data root: "
                 "port=1234 pid=11, published in x; nothing was done")
        body = '{"address":"127.0.0.1","port":1234,"protocol":"p","pid":"11"}'
        self.assertEqual(one_host_problems([winner, loser], 1234, 11, body), [],
                         "the control group is red to begin with")
        both = (0, "[SESSION] start address=127.0.0.1 port=5678 protocol=p pid=22 authentication=none\n",
                "")
        problems = one_host_problems([winner, both], 1234, 11, body)
        self.assertTrue(problems, "two hosts on one data root is still green: this criterion would "
                                  "never notice the very thing it is for")
        self.assertIn("2 of the two starts", "\n".join(problems))
        #   另一条路：文件里写着另一台（先起的那一台于是谁也找不到）。
        elsewhere = '{"address":"127.0.0.1","port":5678,"protocol":"p","pid":"22"}'
        problems = one_host_problems([winner, loser], 1234, 11, elsewhere)
        self.assertTrue(problems, "a port file naming another host is still green")
        self.assertIn("5678", "\n".join(problems))
        self.assertTrue(one_host_problems([winner, loser], 1234, 11, None),
                        "a data root with no port file at all is still green")
        #   一条什么都没说的输家（没点名那一台）也一样。
        quiet = (2, "", "[FAIL] --session start: nothing was done")
        self.assertTrue(one_host_problems([winner, quiet], 1234, 11, body),
                        "a refusal that names neither the port nor the pid is still green")

    def test_the_same_root_takes_a_host_again_once_that_one_is_gone(self):
        """对照臂：那条拒绝不是"这条手势总是拒绝"—— 同一份数据根上收掉之后还能再起一台。"""
        data = a_data_root("again-after-a-stop")
        with a_host(data) as first:
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop is not green: rc=%d stdout=%r stderr=%r"
                             % (stopped.returncode, fold(stopped.stdout), fold(stopped.stderr)))
            self.assertTrue(await_gone(first.pid, seconds=15),
                            "pid %d is still in the process list after --session stop" % first.pid)
            second = start_a_host(data)
            self.assertNotEqual(second.port, first.port,
                                "the second host came back on the very same port %d: this reading "
                                "cannot tell it from the first one" % second.port)
            self.assertTrue(second.alive(), "the host started after a stop is not running")

    def test_a_refusal_that_does_not_name_the_host_goes_red(self):
        """反证：同一处判定喂一句**没有端口号**的拒绝必须红并点名它少了什么。"""
        good = subprocess.CompletedProcess([], 2, "",
                                           "[FAIL] --session start: a host is already serving this data "
                                           "root: port=1234 pid=5678, published in x; nothing was done")
        self.assertEqual(already_serving_problems(good, 1234, 5678), [],
                         "the control group is red to begin with")
        doctored = subprocess.CompletedProcess([], 2, "",
                                               "[FAIL] --session start: a host is already serving this "
                                               "data root; a second host was not started; nothing was "
                                               "done")
        problems = already_serving_problems(doctored, 1234, 5678)
        self.assertTrue(problems, "a refusal that names neither the port nor the pid is still green: "
                                  "this criterion would be silent about the two numbers it is for")
        joined = "\n".join(problems)
        self.assertIn("1234", joined)
        self.assertIn("5678", joined)
        #   另一半：带着端口号却印到了 stdout 上（那一路上只有读数）也必须红。
        loud = subprocess.CompletedProcess([], 0, "[SESSION] start port=1234 pid=5678\n", "")
        self.assertTrue(already_serving_problems(loud, 1234, 5678),
                        "a second start that 'succeeded' on stdout is still green")


# ============================ 二、收摊之后什么都不留 ============================


class TheLeftoversTest(unittest.TestCase):
    """起-收一轮：仓库里没有新文件，数据根里只有那一份端口文件（起的时候在、收掉之后不在）。"""

    def test_a_round_leaves_nothing_behind(self):
        data = a_data_root("nothing-left-behind")
        before = repository_state()
        host = start_a_host(data)
        try:
            while_up = files_in(data)
            self.assertTrue(host.alive(), "the host is not running: the readings below would be about "
                                          "a data root nobody is using")
        finally:
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop is not green: rc=%d stdout=%r stderr=%r"
                             % (stopped.returncode, fold(stopped.stdout), fold(stopped.stderr)))
        problems = leftovers_problems(before, repository_state(), while_up, files_in(data))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_round_that_left_something_goes_red(self):
        """反证：同一处判定喂一份"多了一个文件"的账必须红并点名那个文件名（两半都喂）。"""
        root_before = ["config/" + PORT_FILE_NAME]
        self.assertEqual(leftovers_problems([], [], root_before, []), [],
                         "the control group is red to begin with")
        repo = leftovers_problems([], ["?? build/test-tmp/oops"], root_before, [])
        self.assertTrue(repo, "a round that added a file to the repository is still green")
        self.assertIn("oops", "\n".join(repo))
        root = leftovers_problems([], [], root_before + ["config/control-port.log"], [])
        self.assertTrue(root, "a data root that grew a second file is still green")
        self.assertIn("control-port.log", "\n".join(root))
        left = leftovers_problems([], [], root_before, ["config/" + PORT_FILE_NAME])
        self.assertTrue(left, "a data root that still holds the port file after the host went down is "
                             "still green")


# ============================ 三、陈旧的那一份 ============================


class TheStaleFileTest(unittest.TestCase):
    """陈旧那份端口文件：连一次问答判活之后点名清掉；还活着的那一份一个字都不动。"""

    def test_start_over_a_stale_file_names_it_and_starts_anyway(self):
        data = a_data_root("start-over-a-stale-file")
        dead = free_port()
        a_port_file(data, dead, 424242)
        proc = run_mmdm("--session", "start", env=environment(MMDM_DATA_DIR=data), timeout=300)
        self.assertEqual(proc.returncode, 0,
                         "--session start over a stale port file reported rc=%d: stdout=%r stderr=%r"
                         % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        self.assertIn(str(dead), proc.stderr,
                      "the line does not name the stale port: %s" % fold(proc.stderr))
        self.assertIn("424242", proc.stderr,
                      "the line does not name the stale pid: %s" % fold(proc.stderr))
        lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
        self.assertEqual(len(lines), 1, "--session start printed %d start lines: %r"
                         % (len(lines), fold(proc.stdout)))
        fields = lines[-1]["fields"]
        try:
            body = read_file(published_file(data))
            self.assertIn('"port":%s' % fields["port"], body,
                          "the host that started after the stale file is not the one that file names "
                          "now: %r" % body)
            self.assertNotEqual(int(fields["port"]), dead,
                                "the new host took the stale port %d: this reading cannot tell the two "
                                "apart" % dead)
            self.assertTrue(process_image_name(int(fields["pid"])),
                            "the host --session start printed is not running")
        finally:
            stop_the_host(data, timeout=120)

    def test_stop_with_only_a_stale_file_names_it_and_removes_it(self):
        data = a_data_root("stop-with-only-a-stale-file")
        dead = free_port()
        a_port_file(data, dead, 424243)
        began = time.time()
        proc = stop_the_host(data)
        self.assertLess(time.time() - began, 60.0,
                        "stop hung on a stale port file (it must not wait out a client)")
        problems = stale_problems(proc, data, dead, 424243, removed=True)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertFalse(os.path.exists(published_file(data)),
                         "that stale file was not removed: %s" % published_file(data))

    def test_a_hand_written_file_with_spaces_is_still_read(self):
        """人手改过的那一份（多几个空格）照样读得回来：那一格的价值不看它旁边有几个空格。"""
        data = a_data_root("a-spaced-file")
        dead = free_port()
        a_port_file(data, dead, 424244, spaced=True)
        proc = stop_the_host(data)
        problems = stale_problems(proc, data, dead, 424244, removed=True)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone(self):
        """读不回来的那一份**不许猜**：具名拒绝，而且一个字节都不动它（猜错的代价是别人的可见性）。"""
        data = a_data_root("not-a-port-file")
        path = published_file(data)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("this is not one JSON object at all\n")
        for gesture in (("--session", "start"), ("--session", "stop")):
            with self.subTest(gesture=gesture):
                proc = run_mmdm(*gesture, env=environment(MMDM_DATA_DIR=data), timeout=300)
                self.assertEqual(proc.returncode, 2,
                                 "%r over a file it cannot read reported rc=%d: stdout=%r stderr=%r"
                                 % (gesture, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
                self.assertEqual(proc.stdout.strip(), "",
                                 "%r printed %r although nothing was done"
                                 % (gesture, fold(proc.stdout)))
                self.assertIn(path, proc.stderr,
                              "that refusal does not name the file it could not read: %s"
                              % fold(proc.stderr))
                self.assertIn("nothing was done", proc.stderr,
                              "that refusal does not say that nothing was done: %s"
                              % fold(proc.stderr))
                self.assertTrue(os.path.exists(path),
                                "%r removed a file it could not read: %s" % (gesture, path))


# ============================ 四、退出时清队列 ============================


class TheExitClearsTheQueueTest(unittest.TestCase):
    """让宿主退的那一条请求：绕开队列、清队列（每条各回一句具名拒绝）、中断正在跑的那条。"""

    def test_the_exit_refuses_every_queued_request_by_name(self):
        data = a_data_root("exit-clears-the-queue")
        host = start_a_host(data)
        long_one = Talker(host.port)
        queued = []
        try:
            long_one.send(the_long_request(data))
            queued = wait_until_the_long_one_runs_with_two_waiting(host)
            quit_answer = exchange(host.port, b'{"op":"quit"}')
            #   这一条请求自己说清了它做了什么：清掉了几条、杀掉的是哪一条。
            self.assertEqual(quit_answer.get("exit_code"), 0,
                             "the quit answer says exit_code=%r: %s"
                             % (quit_answer.get("exit_code"), fold(quit_answer.get("text") or "")))
            control = quit_answer.get("control") or {}
            self.assertEqual(control.get("cleared"), len(queued),
                             "the quit answer reports cleared=%r while %d request(s) were waiting: %s"
                             % (control.get("cleared"), len(queued),
                                fold(quit_answer.get("text") or "")))
            self.assertEqual((control.get("killed") or {}).get("op"), "run_operator",
                             "the quit answer does not name the request it interrupted: %s"
                             % fold(json.dumps(control)))
            self.assertNotIn("state", quit_answer,
                             "the quit answer carries a state block: it is a control-class answer")
            #   每条排队的请求各回一句具名拒绝（点名它等的是谁）。
            for index, talker in enumerate(queued):
                problems = cleared_refusal_problems(talker.read(), "run_operator")
                self.assertEqual(problems, [], "queued request %d:\n%s" % (index, "\n".join(problems)))
            #   正在被中断的那条**自己的答案照样送到**（它那条请求的读写契约一个字没改）。
            interrupted = long_one.read()
            self.assertIsNotNone(interrupted,
                                 "the request that was interrupted got no answer at all: its own "
                                 "request/answer contract did not survive this exit")
            self.assertEqual(interrupted.get("op"), "run_operator",
                             "that answer belongs to another request: %r" % interrupted.get("op"))
            #   宿主真的走了：那个进程不在了、那个端口不再答应、那份端口文件也不在了。
            self.assertTrue(await_gone(host.pid, seconds=20),
                            "pid %d is still in the process list after that quit" % host.pid)
            self.assertFalse(port_answers(host.port, timeout=10.0),
                             "127.0.0.1:%d still answers after that quit" % host.port)
            self.assertFalse(os.path.exists(published_file(data)),
                             "the host went down and left %s behind" % published_file(data))
        finally:
            long_one.close()
            for talker in queued:
                talker.close()
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)

    def test_stop_takes_that_host_down_with_two_requests_waiting(self):
        """同一条路，走的是命令行那条手势：--session stop（不带端口号）也要清队列。"""
        data = a_data_root("stop-clears-the-queue")
        host = start_a_host(data)
        long_one = Talker(host.port)
        queued = []
        try:
            long_one.send(the_long_request(data))
            queued = wait_until_the_long_one_runs_with_two_waiting(host)
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop reported rc=%d while it cleared the queue: stdout=%r "
                             "stderr=%r" % (stopped.returncode, fold(stopped.stdout),
                                            fold(stopped.stderr)))
            for index, talker in enumerate(queued):
                problems = cleared_refusal_problems(talker.read(), "run_operator")
                self.assertEqual(problems, [], "queued request %d:\n%s" % (index, "\n".join(problems)))
            self.assertTrue(await_gone(host.pid, seconds=20),
                            "pid %d is still in the process list after --session stop" % host.pid)
            self.assertFalse(os.path.exists(published_file(data)),
                             "the host went down and left %s behind" % published_file(data))
        finally:
            long_one.close()
            for talker in queued:
                talker.close()
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)

    def test_two_requests_get_their_own_answers_when_nobody_is_leaving(self):
        """对照臂：同样两条请求，没人在退出的时候**各自跑过**（rc=0）—— 那句拒绝是退出带来的。"""
        data = a_data_root("nobody-is-leaving")
        with a_host(data) as host:
            first = host.ask({"op": "run_operator", "operator": "version"})
            second = host.ask({"op": "phases"})
            for label, answer in (("run_operator version", first), ("phases", second)):
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the %s request did not run on a host nobody is leaving: %s"
                                 % (label, fold(answer.get("refusal") or answer.get("text") or "")))
                self.assertIs(answer.get("refused"), False,
                              "the %s request was refused on a host nobody is leaving" % label)

    def test_a_refusal_that_does_not_name_what_it_waited_behind_goes_red(self):
        """反证：同一处判定喂一封"拒了但没点名"的答案必须红并点名那两样。"""
        good = {"refused": True, "exit_code": 2,
                "refusal": "control_port: refusing: the host was asked by name to exit; nothing was "
                           "done (it was waiting behind the run_operator request)"}
        self.assertEqual(cleared_refusal_problems(good, "run_operator"), [],
                         "the control group is red to begin with")
        silent = {"refused": True, "exit_code": 2,
                  "refusal": "control_port: refusing: the queue was cleared"}
        problems = cleared_refusal_problems(silent, "run_operator")
        self.assertTrue(problems, "a refusal that says neither 'nothing was done' nor what it waited "
                                  "behind is still green")
        self.assertIn("nothing was done", "\n".join(problems))
        self.assertTrue(cleared_refusal_problems({"refused": False, "exit_code": 0, "refusal": ""},
                                                 "run_operator"),
                        "an answer that ran through is still green")
        self.assertTrue(cleared_refusal_problems(None, "run_operator"),
                        "no answer at all is still green")


# ============================ 五、kill 一个字没改（同一条语义的对照臂） ============================


class TheKillStillClearsItTest(unittest.TestCase):
    """kill 与"让它退"是**同一类**语义：同一条长活在跑，两条排队的请求得到同形的具名拒绝。"""

    def test_kill_clears_the_queue_the_same_way_and_the_host_stays(self):
        data = a_data_root("kill-still-clears")
        host = start_a_host(data)
        long_one = Talker(host.port)
        queued = []
        try:
            long_one.send(the_long_request(data))
            queued = wait_until_the_long_one_runs_with_two_waiting(host)
            kill_answer = exchange(host.port, b'{"op":"kill"}')
            self.assertEqual(kill_answer.get("exit_code"), 0,
                             "kill reported exit_code=%r while a request was running: %s"
                             % (kill_answer.get("exit_code"),
                                fold(kill_answer.get("refusal") or kill_answer.get("text") or "")))
            control = kill_answer.get("control") or {}
            self.assertEqual(control.get("cleared"), len(queued),
                             "kill reports cleared=%r while %d request(s) were waiting"
                             % (control.get("cleared"), len(queued)))
            self.assertEqual((control.get("killed") or {}).get("op"), "run_operator",
                             "kill does not name the request it killed: %s" % fold(json.dumps(control)))
            for index, talker in enumerate(queued):
                problems = cleared_refusal_problems(talker.read(), "run_operator")
                self.assertEqual(problems, [], "queued request %d:\n%s" % (index, "\n".join(problems)))
            #   kill **不带走这一台**：定位不同（它杀那一条活），宿主照旧答、那份文件照旧在。
            self.assertTrue(host.alive(), "the host is gone after a kill: kill is not the exit")
            self.assertTrue(port_answers(host.port),
                            "127.0.0.1:%d stopped answering after a kill" % host.port)
            self.assertTrue(os.path.exists(published_file(data)),
                            "a kill removed the port file of a host that is still up")
            self.assertEqual(int(host.ask({"op": "status"}).get("port", 0)), host.port,
                             "the host that survived a kill does not answer its own status")
        finally:
            long_one.close()
            for talker in queued:
                talker.close()
            stop_the_host(data, timeout=120)
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)


# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 16 条用例划成五块：一份数据根上至多一台 / 什么都不留 / 陈旧那一份 / 退出清队列 /
    kill 那一条对照臂。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是五、不跟随 -j（ADR-0027）。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    五块为什么彼此独立：每一块自己起宿主、自己拿一份**空的数据根**（build/test-tmp/t136-host-life/
    下按臂分的子目录），端口由系统给；本模块一件产物都不落在别处（那两次 bake 落在它们各自那条臂的
    数据根里）。其中最贵的那两块各自只在等一条**真的在跑的长活**（约 2 s 的 bake）与那次退出，
    彼此不相交。
    """
    return (
        block("one-per-data-root",
              "一个数据根上至多一台：起第一台、再发一次（被具名拒绝）、收掉、再起一台，以及**同一"
              "瞬间发两次**那两轮（一轮撞时间差、一轮把那个窗口按构造开出来）。它自己的数据根与"
              "端口，与另外四块不相交。",
              TheSecondStartTest.test_the_second_start_is_refused_and_names_the_host_that_is_running,
              TheSecondStartTest.test_the_same_root_takes_a_host_again_once_that_one_is_gone,
              TheSecondStartTest.test_two_starts_at_the_very_same_moment_leave_exactly_one_host,
              TheSecondStartTest.test_two_starts_that_both_won_go_red,
              TheSecondStartTest.test_a_refusal_that_does_not_name_the_host_goes_red),

        block("no-leftovers",
              "起-收一轮前后：仓库的账与数据根里的文件清单（自己起一台、收掉）。它与另外四块不相交"
              "（自己的数据根、自己的宿主），而且只读仓库、不写它。",
              TheLeftoversTest.test_a_round_leaves_nothing_behind,
              TheLeftoversTest.test_a_round_that_left_something_goes_red),

        block("the-stale-file",
              "陈旧那份端口文件：起的时候点名清掉、只停的时候点名清掉、带空格的那一份照样读得回来、"
              "读不回来的那一份具名拒绝且不动它。前两条各起 / 各停一次自己的宿主，与另外四块不相交。",
              TheStaleFileTest.test_start_over_a_stale_file_names_it_and_starts_anyway,
              TheStaleFileTest.test_stop_with_only_a_stale_file_names_it_and_removes_it,
              TheStaleFileTest.test_a_hand_written_file_with_spaces_is_still_read,
              TheStaleFileTest.test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone),

        block("exit-clears-the-queue",
              "退出时清队列：两条真的排在那条长活后面的请求各拿一句具名拒绝，那条长活自己的答案照样"
              "送到，而宿主真的走了。它自己那一份数据根与那一台宿主，与另外四块不相交（--session "
              "stop 那一条是同一个形状的第二次，等的是同一个界）。",
              TheExitClearsTheQueueTest.test_the_exit_refuses_every_queued_request_by_name,
              TheExitClearsTheQueueTest.test_stop_takes_that_host_down_with_two_requests_waiting,
              TheExitClearsTheQueueTest.test_two_requests_get_their_own_answers_when_nobody_is_leaving,
              TheExitClearsTheQueueTest.test_a_refusal_that_does_not_name_what_it_waited_behind_goes_red),

        block("kill-still-clears-it",
              "kill 那一条语义的对照臂：同一条长活、同样两条排队的请求，kill 清队列时那句话同形，而"
              "宿主留下来。它自己那一份数据根，与另外四块不相交。",
              TheKillStillClearsItTest.test_kill_clears_the_queue_the_same_way_and_the_host_stays),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
