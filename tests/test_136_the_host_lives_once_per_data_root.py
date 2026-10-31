#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是1 条英文句子断言（例如「nothing was done」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
行数与键集合这一族（票 05 补判）：数出来的东西留在原样 —— 这里的「恰好 N 行」判的是「读数少了一条」这件坏法，行数多了不是合法改动会做的事；把字面量换成地板的做法试过，是放宽，已退回。
票 09 削过：删了5 条只做反证；留下的十二条判的是一个数据根一台宿主、残留与陈旧文件、退出与 kill 清队列。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。

票 14（文本 / i18n）：删了判词 needle（2 of the two starts）；两条并发的 start 只留一条 start 行、
problems 非空仍在判。重新立的条件：判词变成一格读数。
票 03 削过：stop 那条不再判排队请求各拿一句具名拒绝（stop 不再往线上发请求，排队那两条的连接随进程
一起断掉）；留下的是「宿主线程被一条被按住的导出占住时，stop 仍按端口文件里的进程号把它收掉」。
"""
# -*- coding: utf-8 -*-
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

from door_support import door  # noqa: E402
from run_all import block  # noqa: E402
import tmp_root  # noqa: E402
import process_identity  # noqa: E402
from test_133_the_first_windowless_host import (  # noqa: E402
    await_gone, exchange, fold, port_answers, process_image_name, session_lines)
from windowless_host_support import a_dead_number   # noqa: E402
from control_port_support import (  # noqa: E402
    EXPORT_HOLD_HELD, EXPORT_HOLD_INJECTION, PREMISE_NOT_MET, SCRIPT_ANSWER_FIELDS, a_hold_dir, a_run_request,
    hold_marked, queue_facts, run_code, wait_for_a_reading)

#   端口把一条"跑脚本"的请求叫做这个名字：这台宿主上现在只有这一条请求会跑东西。
RUN_SCRIPT_OP = "run_script"

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t136-host-life")

PORT_FILE_NAME = "control-port.json"
HELD = EXPORT_HOLD_HELD


def environment(**overrides):
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_HOST_CLAIM_HOLD",
                 "MMDM_CONTROL_PORT_QUIT_FAULT", "MMDM_CONTROL_PORT_SEND_FAULT",
                 "MMDM_CONTROL_PORT_MODAL", "MMDM_EXPORT_HOLD", "MMDM_DATA_DIR", "MMDM_DATA_MODE",
                 "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def a_data_root(label):
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def published_file(data):
    return data + "/config/" + PORT_FILE_NAME


def read_file(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def files_in(data):
    found = []
    for base, _dirs, names in os.walk(data):
        for name in names:
            found.append(os.path.relpath(os.path.join(base, name), data).replace(os.sep, "/"))
    return sorted(found)


def repository_state():
    proc = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT)
    return [line for line in proc.stdout.splitlines() if line.strip()]


def a_protocol():
    proc = run_mmdm("--api-json", env=environment())
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s"
                             % (proc.returncode, fold(proc.stderr)))
    return json.loads(proc.stdout)["control_port"]["protocol"]


def a_port_file(data, port, pid, spaced=False):
    body = {"address": "127.0.0.1", "port": port, "protocol": a_protocol(), "pid": str(pid),
            "authentication": "none", "limits": {}}
    path = published_file(data)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body, ensure_ascii=False,
                                separators=None if spaced else (",", ":")))
    return path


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



class Host(object):

    def __init__(self, data, port, pid):
        self.data = data
        self.port = port
        self.pid = pid
        self.identity = process_identity.of(
            pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def ask(self, request):
        return exchange(self.port, json.dumps(request).encode("utf-8"))

    def alive(self):
        return process_image_name(self.pid) != ""


class Talker(object):
    """请求以 NUL 结尾、客户端不半关（与仓里那套客户端同形），而且不设读超时"""

    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port))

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


def start_a_host(data, env=None):
    env = environment(MMDM_DATA_DIR=data) if env is None else env
    proc = run_mmdm("--session", "start", env=env)
    lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
    if proc.returncode != 0 or not lines:
        raise AssertionError("--session start did not report a host in %s (rc=%d): stdout=%r stderr=%r"
                             % (data, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    fields = lines[-1]["fields"]
    return Host(data, int(fields["port"]), int(fields["pid"]))


def stop_the_host(data, env=None):
    return run_mmdm("--session", "stop", env=environment(MMDM_DATA_DIR=data) if env is None else env)


@contextlib.contextmanager
def a_host(data, env=None):
    host = start_a_host(data, env=env)
    try:
        yield host
    finally:
        try:
            stop_the_host(data, env=env)
        except (OSError, subprocess.SubprocessError):
            pass
        if host.alive():
            process_identity.collect(host.identity)
            await_gone(host.pid)


def export_request(product):
    return a_run_request("import mmdm\nmmdm.invoke_operator('export_baked_vmd', path=%r)\n" % product)


def the_long_request(data):
    return export_request(os.path.join(data, "long-one-baked.vmd"))


def load_the_fixture(host):
    for operator, params in door(MODEL, MOTION):
        answer = entry_answer(host, operator, params)
        if answer.get("exit_code") != 0:
            raise AssertionError("%s did not run on that host (%r): %s"
                                 % (operator, params, fold(answer.get("text") or "")))
    answer = entry_answer(host, "state")
    if not answer.get("data"):
        raise AssertionError("asking that host for its session state got no state document back: %s"
                             % fold(json.dumps(sorted(answer))))
    return answer["data"]


def the_flight_is_parked_problems(parked, want_waiting):
    problems = []
    if not parked.get("held"):
        problems.append("%s: no %s appeared while that export was in flight, so %s opened no window at "
                        "all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE_NOT_MET, parked.get("held_path"), EXPORT_HOLD_INJECTION))
    if parked.get("running_op") != RUN_SCRIPT_OP:
        problems.append("%s: the port does not name that long request as the one running (%r), so 'this "
                        "export is really in flight right now' is not what was observed"
                        % (PREMISE_NOT_MET, parked.get("running_op")))
    if int(parked.get("queue_depth", 0)) < want_waiting:
        problems.append("%s: the queue holds %r request(s) while that export is parked (%d were sent "
                        "behind it), so 'the exit clears the queue' would be judging a queue that never "
                        "filled up" % (PREMISE_NOT_MET, parked.get("queue_depth"), want_waiting))
    return problems


def wait_until_the_long_one_is_parked_with_two_waiting(host, root):
    queued = []
    try:
        wait_for_a_reading(lambda: host.ask({"op": "status"}),
                           lambda got: hold_marked(root, HELD) and queue_facts(got)[0] == RUN_SCRIPT_OP)
        for index in range(2):
            talker = Talker(host.port)
            talker.send(a_run_request("import mmdm\nresult['n'] = %d\n" % index))
            queued.append(talker)
        reading = wait_for_a_reading(
            lambda: host.ask({"op": "status"}),
            lambda got: (hold_marked(root, HELD) and queue_facts(got)[0] == RUN_SCRIPT_OP
                         and queue_facts(got)[1] >= len(queued)))
    except BaseException:
        for talker in queued:
            talker.close()
        raise
    op, depth, polls, running_ms = queue_facts(reading)
    return queued, {"held": hold_marked(root, HELD), "running_op": op, "queue_depth": depth,
                    "polls": polls, "running_ms": running_ms,
                    "held_path": os.path.join(root, HELD)}




def already_serving_problems(proc, port, pid):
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




class TheSecondStartTest(unittest.TestCase):

    def test_the_second_start_is_refused_and_names_the_host_that_is_running(self):
        data = a_data_root("one-per-root")
        host = start_a_host(data)
        try:
            second = run_mmdm("--session", "start", env=environment(MMDM_DATA_DIR=data))
            problems = already_serving_problems(second, host.port, host.pid)
            self.assertEqual(problems, [], "\n".join(problems))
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
            stop_the_host(data)
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)


    def test_two_starts_that_really_overlap_leave_exactly_one_host(self):
        data = a_data_root("two-at-once")
        env = environment(MMDM_DATA_DIR=data, MMDM_SESSION_HOST_CLAIM_HOLD="800")
        procs = [subprocess.Popen([MMDM, "--session", "start"], cwd=ROOT, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  encoding="utf-8", errors="replace") for _ in range(2)]
        results = []
        try:
            for proc in procs:
                out, err = proc.communicate()
                results.append((proc.returncode, out, err))
            winners = [line for _rc, out, _err in results for line in session_lines(out)
                       if line["verb"] == "start"]
            self.assertEqual(len(winners), 1,
                             "the two overlapping starts printed %d 'started a host' lines (rc=%r): %s"
                             % (len(winners), [item[0] for item in results],
                                fold(" / ".join(err for _rc, _out, err in results))))
            port = int(winners[0]["fields"]["port"])
            pid = int(winners[0]["fields"]["pid"])
            body = read_file(published_file(data)) if os.path.isfile(published_file(data)) else None
            problems = one_host_problems(results, port, pid, body)
            self.assertEqual(problems, [], "\n".join(problems))
            answer = exchange(port, json.dumps({"op": "status"}).encode("utf-8"))
            self.assertEqual(int(answer.get("port", 0)), port,
                             "the host that reported port=%d does not answer on it: %r"
                             % (port, fold(json.dumps(answer))))
            self.assertEqual(int(answer.get("pid", 0)), pid,
                             "the host that reported pid=%d is not the one answering: %r"
                             % (pid, fold(json.dumps(answer))))
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop after that overlap is not green: rc=%d stdout=%r "
                             "stderr=%r" % (stopped.returncode, fold(stopped.stdout),
                                            fold(stopped.stderr)))
            self.assertTrue(await_gone(pid),
                            "pid %d is still in the process list after --session stop" % pid)
            self.assertFalse(os.path.exists(published_file(data)),
                             "that round left %s behind" % published_file(data))
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            for _rc, out, _err in results:
                for line in session_lines(out):
                    if line["verb"] != "start":
                        continue
                    their_pid = int(line["fields"]["pid"])
                    if process_image_name(their_pid):
                        process_identity.collect(process_identity.of(
                            their_pid,
                            witness="the start line of the host that won this data root"))
                        await_gone(their_pid)
            stop_the_host(data)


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
        elsewhere = '{"address":"127.0.0.1","port":5678,"protocol":"p","pid":"22"}'
        problems = one_host_problems([winner, loser], 1234, 11, elsewhere)
        self.assertTrue(problems, "a port file naming another host is still green")
        self.assertIn("5678", "\n".join(problems))
        self.assertTrue(one_host_problems([winner, loser], 1234, 11, None),
                        "a data root with no port file at all is still green")
        quiet = (2, "", "[FAIL] --session start: nothing was done")
        self.assertTrue(one_host_problems([winner, quiet], 1234, 11, body),
                        "a refusal that names neither the port nor the pid is still green")

    def test_the_same_root_takes_a_host_again_once_that_one_is_gone(self):
        data = a_data_root("again-after-a-stop")
        with a_host(data) as first:
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop is not green: rc=%d stdout=%r stderr=%r"
                             % (stopped.returncode, fold(stopped.stdout), fold(stopped.stderr)))
            self.assertTrue(await_gone(first.pid),
                            "pid %d is still in the process list after --session stop" % first.pid)
            second = start_a_host(data)
            self.assertNotEqual(second.port, first.port,
                                "the second host came back on the very same port %d: this reading "
                                "cannot tell it from the first one" % second.port)
            self.assertTrue(second.alive(), "the host started after a stop is not running")

class TheLeftoversTest(unittest.TestCase):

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

class TheStaleFileTest(unittest.TestCase):

    def test_start_over_a_stale_file_names_it_and_starts_anyway(self):
        data = a_data_root("start-over-a-stale-file")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale port file --session start reads"), 424242)
            proc = run_mmdm("--session", "start", env=environment(MMDM_DATA_DIR=data))
            self.assertEqual(proc.returncode, 0,
                             "--session start over a stale port file reported rc=%d: stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            self.assertIn(str(dead.number), proc.stderr,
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
                self.assertNotEqual(int(fields["port"]), dead.number,
                                    "the new host took the stale port %d: this arm holds that number for "
                                    "the whole test (nobody can be handed it), so this reading cannot tell "
                                    "the two apart" % dead.number)
                self.assertTrue(process_image_name(int(fields["pid"])),
                                "the host --session start printed is not running")
            finally:
                stop_the_host(data)

    def test_stop_with_only_a_stale_file_names_it_and_removes_it(self):
        data = a_data_root("stop-with-only-a-stale-file")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale port file --session stop reads"), 424243)
            proc = stop_the_host(data)
            problems = stale_problems(proc, data, dead.number, 424243, removed=True)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertFalse(os.path.exists(published_file(data)),
                             "that stale file was not removed: %s" % published_file(data))

    def test_a_hand_written_file_with_spaces_is_still_read(self):
        data = a_data_root("a-spaced-file")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale (hand written) file --session stop reads"),
                        424244, spaced=True)
            proc = stop_the_host(data)
            problems = stale_problems(proc, data, dead.number, 424244, removed=True)
            self.assertEqual(problems, [], "\n".join(problems))

    def test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone(self):
        data = a_data_root("not-a-port-file")
        path = published_file(data)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("this is not one JSON object at all\n")
        for gesture in (("--session", "start"), ("--session", "stop")):
            with self.subTest(gesture=gesture):
                proc = run_mmdm(*gesture, env=environment(MMDM_DATA_DIR=data))
                self.assertEqual(proc.returncode, 2,
                                 "%r over a file it cannot read reported rc=%d: stdout=%r stderr=%r"
                                 % (gesture, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
                self.assertEqual(proc.stdout.strip(), "",
                                 "%r printed %r although nothing was done"
                                 % (gesture, fold(proc.stdout)))
                self.assertIn(path, proc.stderr,
                              "that refusal does not name the file it could not read: %s"
                              % fold(proc.stderr))
                self.assertTrue(os.path.exists(path),
                                "%r removed a file it could not read: %s" % (gesture, path))




class TheExitAndTheBusyHostTest(unittest.TestCase):

    def test_the_exit_refuses_every_queued_request_by_name(self):
        data = a_data_root("exit-clears-the-queue")
        hold = a_hold_dir(data, "hold")
        host = start_a_host(data, env=environment(MMDM_DATA_DIR=data, MMDM_EXPORT_HOLD=hold))
        long_one = Talker(host.port)
        queued = []
        try:
            the_state = load_the_fixture(host)
            long_one.send(the_long_request(data))
            queued, parked = wait_until_the_long_one_is_parked_with_two_waiting(host, hold)
            problems = the_flight_is_parked_problems(parked, len(queued))
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertTrue(the_state.get("has_motion"),
                            "this host holds no motion, so that export had nothing to bake and would not "
                            "have parked at all: %s" % fold(json.dumps(the_state)))
            quit_answer = exchange(host.port, b'{"op":"quit"}')
            self.assertEqual(quit_answer.get("exit_code"), 0,
                             "the quit answer says exit_code=%r: %s"
                             % (quit_answer.get("exit_code"), fold(quit_answer.get("text") or "")))
            control = quit_answer.get("control") or {}
            self.assertEqual(control.get("cleared"), len(queued),
                             "the quit answer reports cleared=%r while %d request(s) were waiting: %s"
                             % (control.get("cleared"), len(queued),
                                fold(quit_answer.get("text") or "")))
            self.assertEqual((control.get("killed") or {}).get("op"), RUN_SCRIPT_OP,
                             "the quit answer does not name the request it interrupted: %s"
                             % fold(json.dumps(control)))
            self.assertNotIn("state", quit_answer,
                             "the quit answer carries a state block: it is a control-class answer")
            for index, talker in enumerate(queued):
                problems = cleared_refusal_problems(talker.read(), RUN_SCRIPT_OP)
                self.assertEqual(problems, [], "queued request %d:\n%s" % (index, "\n".join(problems)))
            interrupted = long_one.read()
            self.assertIsNotNone(interrupted,
                                 "the request that was interrupted got no answer at all: its own "
                                 "request/answer contract did not survive this exit")
            self.assertEqual(sorted(interrupted), sorted(SCRIPT_ANSWER_FIELDS),
                             "the answer on that connection is not the code answer of the request that was"
                             " interrupted: %r" % sorted(interrupted))
            self.assertTrue(await_gone(host.pid),
                            "pid %d is still in the process list after that quit" % host.pid)
            self.assertFalse(port_answers(host.port),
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

    def test_stop_takes_that_busy_host_down_by_its_process(self):
        data = a_data_root("stop-a-busy-host")
        hold = a_hold_dir(data, "hold")
        host = start_a_host(data, env=environment(MMDM_DATA_DIR=data, MMDM_EXPORT_HOLD=hold))
        long_one = Talker(host.port)
        queued = []
        try:
            the_state = load_the_fixture(host)
            long_one.send(the_long_request(data))
            queued, parked = wait_until_the_long_one_is_parked_with_two_waiting(host, hold)
            problems = the_flight_is_parked_problems(parked, len(queued))
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertTrue(the_state.get("has_motion"),
                            "this host holds no motion, so that export had nothing to bake and would not "
                            "have parked at all: %s" % fold(json.dumps(the_state)))
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop reported rc=%d while the host's thread was busy: stdout=%r "
                             "stderr=%r" % (stopped.returncode, fold(stopped.stdout),
                                            fold(stopped.stderr)))
            lines = [line for line in session_lines(stopped.stdout) if line["verb"] == "stop"]
            self.assertEqual(len(lines), 1, "stop printed %d stop lines: %r"
                             % (len(lines), fold(stopped.stdout)))
            self.assertEqual(lines[0]["fields"].get("exit_code"), "0",
                             "the stop line says exit_code=%r: the judgement was that the host went down"
                             % lines[0]["fields"].get("exit_code"))
            self.assertEqual(int(lines[0]["fields"].get("port", 0)), host.port,
                             "the stop line names port %r while start printed %r"
                             % (lines[0]["fields"].get("port"), host.port))
            self.assertTrue(await_gone(host.pid),
                            "pid %d is still in the process list after --session stop" % host.pid)
            self.assertFalse(port_answers(host.port),
                             "127.0.0.1:%d still answers after --session stop" % host.port)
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
        data = a_data_root("nobody-is-leaving")
        with a_host(data) as host:
            first = entry_answer(host, "version", entry="execute_operator")
            second = entry_answer(host, "phases", entry="execute_operator")
            for label, answer in (("version", first), ("phases", second)):
                self.assertEqual(answer.get("exit_code"), 0,
                                 "the %s request did not run on a host nobody is leaving: %s"
                                 % (label, fold(answer.get("text") or "")))
                self.assertIs(answer.get("refused"), False,
                              "the %s request was refused on a host nobody is leaving" % label)

class TheKillStillClearsItTest(unittest.TestCase):

    def test_kill_clears_the_queue_the_same_way_and_the_host_stays(self):
        data = a_data_root("kill-still-clears")
        hold = a_hold_dir(data, "hold")
        host = start_a_host(data, env=environment(MMDM_DATA_DIR=data, MMDM_EXPORT_HOLD=hold))
        long_one = Talker(host.port)
        queued = []
        try:
            the_state = load_the_fixture(host)
            long_one.send(the_long_request(data))
            queued, parked = wait_until_the_long_one_is_parked_with_two_waiting(host, hold)
            problems = the_flight_is_parked_problems(parked, len(queued))
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertTrue(the_state.get("has_motion"),
                            "this host holds no motion, so that export had nothing to bake and would not "
                            "have parked at all: %s" % fold(json.dumps(the_state)))
            kill_answer = exchange(host.port, b'{"op":"kill"}')
            self.assertEqual(kill_answer.get("exit_code"), 0,
                             "kill reported exit_code=%r while a request was running: %s"
                             % (kill_answer.get("exit_code"),
                                fold(kill_answer.get("refusal") or kill_answer.get("text") or "")))
            control = kill_answer.get("control") or {}
            self.assertEqual(control.get("cleared"), len(queued),
                             "kill reports cleared=%r while %d request(s) were waiting"
                             % (control.get("cleared"), len(queued)))
            self.assertEqual((control.get("killed") or {}).get("op"), RUN_SCRIPT_OP,
                             "kill does not name the request it killed: %s" % fold(json.dumps(control)))
            for index, talker in enumerate(queued):
                problems = cleared_refusal_problems(talker.read(), RUN_SCRIPT_OP)
                self.assertEqual(problems, [], "queued request %d:\n%s" % (index, "\n".join(problems)))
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
            stop_the_host(data)
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)


# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("one-per-data-root",
              "一个数据根上至多一台：起第一台、再发一次（被具名拒绝）、收掉、再起一台，以及那两个"
              "发起**真的同时**走到“这里有没有别人”那一步的那一轮（$MMDM_SESSION_HOST_CLAIM_HOLD "
              "按构造开出来；“就那样同时发”那一轮已按 load 族票 08 删掉）。它自己的数据根与端口，"
              "与另外四块不相交。",
              TheSecondStartTest.test_the_second_start_is_refused_and_names_the_host_that_is_running,
              TheSecondStartTest.test_the_same_root_takes_a_host_again_once_that_one_is_gone,
              TheSecondStartTest.test_two_starts_that_really_overlap_leave_exactly_one_host),

        block("no-leftovers",
              "起-收一轮前后：仓库的账与数据根里的文件清单（自己起一台、收掉）。它与另外四块不相交"
              "（自己的数据根、自己的宿主），而且只读仓库、不写它。",
              TheLeftoversTest.test_a_round_leaves_nothing_behind,
),

        block("the-stale-file",
              "陈旧那份端口文件：起的时候点名清掉、只停的时候点名清掉、带空格的那一份照样读得回来、"
              "读不回来的那一份具名拒绝且不动它。前两条各起 / 各停一次自己的宿主，与另外四块不相交。",
              TheStaleFileTest.test_start_over_a_stale_file_names_it_and_starts_anyway,
              TheStaleFileTest.test_stop_with_only_a_stale_file_names_it_and_removes_it,
              TheStaleFileTest.test_a_hand_written_file_with_spaces_is_still_read,
              TheStaleFileTest.test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone),

        block("exit-clears-the-queue",
              "退出时清队列：两条真的排在那条长活后面的请求各拿一句具名拒绝，那条长活自己的答案照样"
              "送到，而宿主真的走了。那条长活是一次**被按住的导出**（$MMDM_EXPORT_HOLD）—— 这一块"
              "自己一份数据根与那一台宿主，与另外四块不相交。按进程号收掉的那一条不再往线上发请求，"
              "所以排队那两条不拿答案：它判的是宿主真的不在、端口不再答、文件不在。",
              TheExitAndTheBusyHostTest.test_the_exit_refuses_every_queued_request_by_name,
              TheExitAndTheBusyHostTest.test_stop_takes_that_busy_host_down_by_its_process,
              TheExitAndTheBusyHostTest.test_two_requests_get_their_own_answers_when_nobody_is_leaving,
),

        block("kill-still-clears-it",
              "kill 那一条语义的对照臂：同一条长活、同样两条排队的请求，kill 清队列时那句话同形，而"
              "宿主留下来。它自己那一份数据根，与另外四块不相交。",
              TheKillStillClearsItTest.test_kill_clears_the_queue_the_same_way_and_the_host_stays),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
