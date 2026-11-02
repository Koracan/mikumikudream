#!/usr/bin/env python3
"""一个数据根一台宿主：第二次 start 被具名拒绝、陈旧端口文件被点名处置、起收一轮不留东西；
被一条长活占住的宿主由它的进程号收掉，而 kill 清掉排在后面的那几条，宿主自己留下来。"""
# -*- coding: utf-8 -*-
import contextlib
import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door, door_script  # noqa: E402
from run_all import block  # noqa: E402
import tmp_root  # noqa: E402
import process_identity  # noqa: E402
from test_133_the_first_windowless_host import (  # noqa: E402
    await_gone, fold, port_answers, process_image_name, session_lines, tasklist)
from windowless_host_support import a_dead_number   # noqa: E402
from control_port_support import (  # noqa: E402
    EXPORT_HOLD_GO, EXPORT_HOLD_HELD, EXPORT_HOLD_INJECTION, PREMISE_NOT_MET, SCRIPT_ANSWER_FIELDS, a_hold_dir,
    a_run_request, kill_the_wire, run_code)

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


#   "已经不在跑"只能用进程表证明：写死的常数迟早会被这台机器的号段挪到身上，产品按规矩说"那个号不是
#   本程序"、不动文件，这条臂就红在一件与陈旧文件无关、也与产品无关的事上。
DEAD_PID_CANDIDATES = (424244, 1044244, 2044244, 3044244, 4044244)


def live_pids():
    found = []
    for cells in csv.reader((tasklist("/FO", "CSV", "/NH") or "").splitlines()):
        if len(cells) >= 2 and cells[1].strip().isdigit():
            found.append(int(cells[1].strip()))
    return found


def a_pid_that_is_not_running(what):
    live = live_pids()
    if not live:
        raise AssertionError("the process table came back empty, so no number can be shown to be free of a "
                             "running process: %s cannot be judged on this machine" % what)
    looked = []
    free = []
    for candidate in DEAD_PID_CANDIDATES:
        image = process_image_name(candidate)
        looked.append("%d (%s)" % (candidate, image or "no process"))
        if image == "":
            free.append(candidate)
    if not free:
        raise AssertionError("every candidate number is a running process (%s), so %s cannot be given a pid "
                             "that provably is not running: that is this machine's process table, not the "
                             "product" % ("; ".join(looked), what))
    #   新号就发在活着的号旁边：离每一个活着的号都最远的那个，最不可能在这条臂读完之前变成真进程。
    return max(free, key=lambda candidate: min(abs(candidate - pid) for pid in live))


class Host(object):

    def __init__(self, data, port, pid):
        self.data = data
        self.port = port
        self.pid = pid
        self.identity = process_identity.of(
            pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def alive(self):
        return process_image_name(self.pid) != ""


def the_host_runs_a_request(host):
    answer = run_code(host.port, "result['up'] = True\n")
    return answer.get("status") == "ok" and (answer.get("result") or {}).get("up") is True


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


EXPORT_STEPS = ("import mmdm\n" + door_script(MODEL, MOTION)
               + "mmdm.invoke_operator('export_baked_vmd', path=%r)['data']\n")

#   长活从那次 C 调用里返回之后还要有下一步在跑：kill 落在"Python 正在跑"这一段，中断由解释器在字节码
#   边界上抛出来；落在被按住的那次 C 调用里就要等它返回才轮到中断，哪一段先到取决于时序。
AFTER_THE_EXPORT_STEPS = ("open(%r, 'w').close()\n"
                          "while True:\n"
                          "    pass\n")

#   那一步自己写下的标记：它的存在就是"这段脚本走到这里了"这个可判事件。
LONG_ONE_RUNS_PYTHON = "long-one-is-running-python"

NEVER_RUNS = ("open(%r, 'w').close()\n"
              "raise AssertionError('this code must never run')\n")


def the_long_request(data, marker=None):
    code = EXPORT_STEPS % os.path.join(data, "long-one-baked.vmd")
    if marker is not None:
        code += AFTER_THE_EXPORT_STEPS % marker
    return a_run_request(code)


def let_the_held_export_go(hold):
    with open(os.path.join(hold, EXPORT_HOLD_GO), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("go\n")


def a_waiter_request(data, label):
    return a_run_request(NEVER_RUNS % os.path.join(data, label))


def entry_answer(port, name, params=None):
    code = ("import mmdm\n"
            "try:\n"
            "    result['answer'] = mmdm.invoke_operator(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['message'] = str(exc)\n" % (name, dict(params or {})))
    seen = run_code(port, code)
    if seen.get("status") != "ok":
        return {"ok": False, "message": str(seen.get("message") or ""), "log": []}
    payload = seen.get("result") or {}
    if "answer" not in payload:
        return {"ok": False, "message": str(payload.get("message") or ""), "log": []}
    answer = payload["answer"] or {}
    log = answer.get("log") or []
    return {"ok": True, "log": log, "text": "\n".join(str(line) for line in log),
            "data": answer.get("data")}


def load_the_fixture(port):
    for operator, params in door(MODEL, MOTION):
        answer = entry_answer(port, operator, params)
        if not answer["ok"]:
            raise AssertionError("%s did not run on that host (%r): %s"
                                 % (operator, params, fold(answer.get("message") or answer.get("text"))))
    answer = entry_answer(port, "state")
    if not answer.get("data"):
        raise AssertionError("asking that host for its session state got nothing back: %s"
                             % fold(json.dumps(answer)))
    return answer["data"]


def the_flight_is_parked_problems(parked):
    problems = []
    if not parked.get("held"):
        problems.append("%s: no %s appeared while that export was in flight, so %s opened no window at "
                        "all (nothing was ever in flight for this criterion to judge)"
                        % (PREMISE_NOT_MET, parked.get("held_path"), EXPORT_HOLD_INJECTION))
        return problems
    if parked.get("answered_while_held"):
        problems.append("%s: the export answered before %s appeared (%s opened nothing: the flight was "
                        "already over)" % (PREMISE_NOT_MET, parked.get("held_path"),
                                           EXPORT_HOLD_INJECTION))
    return problems


def wait_until_the_long_one_is_parked(host, root, long_answer, attempts=2000000):
    path = os.path.join(root, HELD)
    for _ in range(attempts):
        if os.path.exists(path):
            return {"held": True, "answered_while_held": "answer" in long_answer, "held_path": path}
        if "answer" in long_answer:
            break
    return {"held": os.path.exists(path), "answered_while_held": "answer" in long_answer,
            "held_path": path}


def wait_until_the_long_one_runs_python(marker, long_answer, attempts=2000000):
    for _ in range(attempts):
        if os.path.exists(marker):
            return {"running": True, "answered_first": "answer" in long_answer, "marker_path": marker}
        if "answer" in long_answer:
            break
    return {"running": os.path.exists(marker), "answered_first": "answer" in long_answer,
            "marker_path": marker}


def the_python_is_running_problems(running):
    if running.get("running"):
        return []
    if running.get("answered_first"):
        return ["%s: the long request answered before its script reached the step after the export, so no step "
                "of it was running Python for a kill to interrupt" % PREMISE_NOT_MET]
    return ["%s: %s never appeared, so that script never reached the step after the export and a kill there "
            "would not be interrupting a running Python step" % (PREMISE_NOT_MET, running.get("marker_path"))]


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


def the_shape(answer, what):
    problems = []
    if not isinstance(answer, dict):
        return ["%s: the answer is not one JSON object: %r" % (what, answer)]
    missing = [name for name in SCRIPT_ANSWER_FIELDS if name not in answer]
    if missing:
        problems.append("%s: the five cells are not all there (missing %s): %r"
                        % (what, missing, sorted(answer)))
    extra = sorted(name for name in answer if name not in SCRIPT_ANSWER_FIELDS)
    if extra:
        problems.append("%s: it carries cells this shape does not have: %s" % (what, extra))
    return problems


def the_five_cells(answer, what):
    problems = the_shape(answer, what)
    if problems and not isinstance(answer, dict):
        return problems
    if answer.get("result") != {}:
        problems.append("%s: nothing ran, so result has to be the empty object: %r"
                        % (what, answer.get("result")))
    if answer.get("stdout") != "" or answer.get("stderr") != "":
        problems.append("%s: nothing ran, so both streams have to be empty: stdout=%r stderr=%r"
                        % (what, answer.get("stdout"), answer.get("stderr")))
    message = answer.get("message")
    if not isinstance(message, str) or not message.strip():
        problems.append("%s: no message says what happened: %r" % (what, message))
    elif "\n" in message:
        problems.append("%s: the message is not one line: %r" % (what, message))
    return problems


def dropped_problems(answer, what):
    if answer is None:
        return ["%s: that queued request got no answer at all" % what]
    problems = the_five_cells(answer, what)
    if answer.get("status") != "error":
        problems.append("%s: a request dropped out of the queue is not reported as error: status=%r"
                        % (what, answer.get("status")))
    message = str(answer.get("message") or "").lower()
    if "kill" not in message:
        problems.append("%s: the message does not name the kill that dropped it: %r"
                        % (what, answer.get("message")))
    if "queue" not in message:
        problems.append("%s: the message does not say it was cleared out of the queue: %r"
                        % (what, answer.get("message")))
    if "AssertionError".lower() in message:
        problems.append("%s: the message blames the script, whose code never ran: %r"
                        % (what, answer.get("message")))
    return problems


def interrupted_problems(answer, what):
    if answer is None:
        return ["%s: the request that was interrupted got no answer at all" % what]
    problems = the_shape(answer, what)
    if answer.get("result") != {}:
        problems.append("%s: the killed run put nothing in result, so it has to be {}: %r"
                        % (what, answer.get("result")))
    if answer.get("stdout") != "":
        problems.append("%s: the killed run printed nothing on stdout: %r"
                        % (what, answer.get("stdout")))
    if answer.get("status") != "error":
        problems.append("%s: the run a kill stopped is not reported as error: status=%r"
                        % (what, answer.get("status")))
    message = str(answer.get("message") or "").lower()
    if "kill" not in message or "interrupt" not in message:
        problems.append("%s: the message does not say this run was interrupted by a kill: %r"
                        % (what, answer.get("message")))
    if "Traceback (most recent call last)" not in str(answer.get("stderr") or ""):
        problems.append("%s: the killed run's stderr carries no traceback of the interrupt: %r"
                        % (what, answer.get("stderr")))
    return problems


def kill_problems(answer, want_dropped):
    problems = the_five_cells(answer, "a kill that stopped something")
    if answer.get("status") != "ok":
        problems.append("a kill that stopped the running request is not ok: status=%r message=%r"
                        % (answer.get("status"), answer.get("message")))
    message = str(answer.get("message") or "").lower()
    if "kill" not in message:
        problems.append("the kill's message does not name what stopped the run: %r"
                        % (answer.get("message"),))
    if str(want_dropped) not in str(answer.get("message") or ""):
        problems.append("the kill's message does not say how many requests it dropped out of the queue "
                        "(%d were waiting behind the running one): %r"
                        % (want_dropped, answer.get("message")))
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
            self.assertTrue(the_host_runs_a_request(host),
                            "the host that is still up does not run a request")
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
            answer = run_code(port, "import os\nresult['pid'] = os.getpid()\n")
            self.assertEqual(answer.get("status"), "ok",
                             "the host that reported port=%d does not answer on it: %r"
                             % (port, fold(json.dumps(answer))))
            self.assertEqual(int((answer.get("result") or {}).get("pid", 0)), pid,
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
            self.assertTrue(the_host_runs_a_request(first),
                            "the first host does not run a request: this round did not use it")
            stopped = stop_the_host(data)
            self.assertEqual(stopped.returncode, 0,
                             "--session stop is not green: rc=%d stdout=%r stderr=%r"
                             % (stopped.returncode, fold(stopped.stdout), fold(stopped.stderr)))
            self.assertTrue(await_gone(first.pid),
                            "pid %d is still in the process list after --session stop" % first.pid)
            self.assertFalse(os.path.exists(published_file(data)),
                             "the first stop left %s behind" % published_file(data))
            second = start_a_host(data)
            self.assertNotEqual(second.port, first.port,
                                "the second host came back on the very same port %d: this reading "
                                "cannot tell it from the first one" % second.port)
            self.assertTrue(second.alive(), "the host started after a stop is not running")
            self.assertTrue(the_host_runs_a_request(second),
                            "the host started after a stop does not run a request")
            self.assertIn('"port":%d' % second.port, read_file(published_file(data)),
                          "the restarted host did not publish its own port file")
            stopped_again = stop_the_host(data)
            self.assertEqual(stopped_again.returncode, 0,
                             "the second --session stop is not green: rc=%d stdout=%r stderr=%r"
                             % (stopped_again.returncode, fold(stopped_again.stdout),
                                fold(stopped_again.stderr)))
            self.assertTrue(await_gone(second.pid),
                            "pid %d is still in the process list after the second --session stop"
                            % second.pid)
            self.assertFalse(os.path.exists(published_file(data)),
                             "the second stop left %s behind" % published_file(data))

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
        stale_pid = a_pid_that_is_not_running("the stale port file --session start reads")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale port file --session start reads"), stale_pid)
            proc = run_mmdm("--session", "start", env=environment(MMDM_DATA_DIR=data))
            self.assertEqual(proc.returncode, 0,
                             "--session start over a stale port file reported rc=%d: stdout=%r stderr=%r"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
            self.assertIn(str(dead.number), proc.stderr,
                          "the line does not name the stale port: %s" % fold(proc.stderr))
            self.assertIn(str(stale_pid), proc.stderr,
                          "the line does not name the stale pid %d: %s" % (stale_pid, fold(proc.stderr)))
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
        stale_pid = a_pid_that_is_not_running("the stale port file --session stop reads")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale port file --session stop reads"), stale_pid)
            proc = stop_the_host(data)
            problems = stale_problems(proc, data, dead.number, stale_pid, removed=True)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertFalse(os.path.exists(published_file(data)),
                             "that stale file was not removed: %s" % published_file(data))

    def test_a_hand_written_file_with_spaces_is_still_read(self):
        data = a_data_root("a-spaced-file")
        stale_pid = a_pid_that_is_not_running("the stale (hand written) file --session stop reads")
        with a_dead_number("the port this arm writes into the stale file") as dead:
            a_port_file(data, dead.hand_over("the stale (hand written) file --session stop reads"),
                        stale_pid, spaced=True)
            proc = stop_the_host(data)
            problems = stale_problems(proc, data, dead.number, stale_pid, removed=True)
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

    def test_stop_takes_that_busy_host_down_by_its_process(self):
        data = a_data_root("stop-a-busy-host")
        hold = a_hold_dir(data, "hold")
        host = start_a_host(data, env=environment(MMDM_DATA_DIR=data, MMDM_EXPORT_HOLD=hold))
        long_one = Talker(host.port)
        long_answer = {}
        try:
            the_state = load_the_fixture(host.port)
            long_one.send(the_long_request(data))
            threading.Thread(target=lambda: long_answer.setdefault("answer", long_one.read()),
                             daemon=True).start()
            parked = wait_until_the_long_one_is_parked(host, hold, long_answer)
            problems = the_flight_is_parked_problems(parked)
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
            if host.alive():
                process_identity.collect(host.identity)
                await_gone(host.pid)

    def test_two_requests_get_their_own_answers_when_nobody_is_leaving(self):
        data = a_data_root("nobody-is-leaving")
        with a_host(data) as host:
            first = run_code(host.port, "result['which'] = 'first'\n")
            second = run_code(host.port, "result['which'] = 'second'\n")
            for label, answer, which in (("the first", first, "first"), ("the second", second, "second")):
                self.assertEqual(answer.get("status"), "ok",
                                 "%s request did not run on a host nobody is leaving: %s"
                                 % (label, fold(answer.get("message"))))
                self.assertEqual((answer.get("result") or {}).get("which"), which,
                                 "%s request answered with another request's result: %r"
                                 % (label, answer.get("result")))
                self.assertEqual(answer.get("message"), "",
                                 "%s request carries a message although nothing went wrong: %r"
                                 % (label, answer.get("message")))

class TheKillStillClearsItTest(unittest.TestCase):

    def test_kill_clears_the_queue_and_the_host_stays(self):
        data = a_data_root("kill-still-clears")
        hold = a_hold_dir(data, "hold")
        marker = os.path.join(data, LONG_ONE_RUNS_PYTHON)
        host = start_a_host(data, env=environment(MMDM_DATA_DIR=data, MMDM_EXPORT_HOLD=hold))
        long_one = Talker(host.port)
        long_answer = {}
        queued = []
        try:
            the_state = load_the_fixture(host.port)
            long_one.send(the_long_request(data, marker))
            reader = threading.Thread(target=lambda: long_answer.setdefault("answer", long_one.read()),
                                      daemon=True)
            reader.start()
            parked = wait_until_the_long_one_is_parked(host, hold, long_answer)
            problems = the_flight_is_parked_problems(parked)
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertTrue(the_state.get("has_motion"),
                            "this host holds no motion, so that export had nothing to bake and would not "
                            "have parked at all: %s" % fold(json.dumps(the_state)))
            #   让被按住的那次 C 调用返回：长活接着往下跑，下面等的是它自己写下的那个标记。
            let_the_held_export_go(hold)
            running = wait_until_the_long_one_runs_python(marker, long_answer)
            problems = the_python_is_running_problems(running)
            self.assertEqual(problems, [], "\n".join(problems))
            for index in range(2):
                talker = Talker(host.port)
                talker.send(a_waiter_request(data, "waiter-%d" % index))
                queued.append(talker)
            kill_answer = kill_the_wire(host.port)
            problems = kill_problems(kill_answer, len(queued))
            self.assertEqual(problems, [], "\n".join(problems))
            for index, talker in enumerate(queued):
                problems = dropped_problems(talker.read(), "queued request %d" % index)
                self.assertEqual(problems, [], "\n".join(problems))
                self.assertFalse(os.path.exists(os.path.join(data, "waiter-%d" % index)),
                                 "queued request %d ran although a kill cleared it out of the queue"
                                 % index)
            reader.join()
            problems = interrupted_problems(long_answer.get("answer"), "the run a kill stopped")
            self.assertEqual(problems, [], "\n".join(problems))
            self.assertTrue(host.alive(), "the host is gone after a kill: kill is not the exit")
            self.assertTrue(the_host_runs_a_request(host),
                            "the host that survived a kill does not run a request")
            self.assertTrue(os.path.exists(published_file(data)),
                            "a kill removed the port file of a host that is still up")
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
              "读不回来的那一份具名拒绝且不动它。前两条各起 / 各停一次自己的宿主，与另外四块不相交；"
              "那份文件里那个「已经不在跑」的号是这一块当场从进程表里挑的（写死的号会撞上真进程）。",
              TheStaleFileTest.test_start_over_a_stale_file_names_it_and_starts_anyway,
              TheStaleFileTest.test_stop_with_only_a_stale_file_names_it_and_removes_it,
              TheStaleFileTest.test_a_hand_written_file_with_spaces_is_still_read,
              TheStaleFileTest.test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone),

        block("stop-a-busy-host",
              "宿主线程被一条**被按住的导出**（$MMDM_EXPORT_HOLD）占住时，--session stop 按端口文件里"
              "的进程号把它收掉：进程不见了、端口不再答、文件不在；另外两条请求在没人离开的宿主上各拿"
              "自己的答案。它自己一份数据根与那一台宿主，与另外四块不相交。",
              TheExitAndTheBusyHostTest.test_stop_takes_that_busy_host_down_by_its_process,
              TheExitAndTheBusyHostTest.test_two_requests_get_their_own_answers_when_nobody_is_leaving,
),

        block("kill-still-clears-it",
              "kill 那一条语义的对照臂：同一条长活、同样两条排队的请求，kill 清掉队列里那两条并点名叫出"
              "它停掉的那一条，而宿主留下来。kill 落在那条长活「从被按住的导出里返回之后仍在跑」的"
              "那一段上（等的是脚本自己写下的标记，不是时刻），所以被停掉那一条的 stderr 是中断自己的"
              "traceback。它自己那一份数据根，与另外四块不相交。",
              TheKillStillClearsItTest.test_kill_clears_the_queue_and_the_host_stays),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
