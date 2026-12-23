#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判包内那个产品能不能被包外的客户端当宿主驱动。

两族：GUI 自带控制端口，收一条 JSON 请求、回一条 JSON 响应；命令行那一份用 --session 起停宿主。两族同形：净化环境、cwd 在包外、跑副本、起不来或连不上就是红。
"""
import json
import os
import sys
import re
import shutil
import socket
import subprocess
import threading
import time

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.common import process_identity
from tools.portable import portable_common as common

from tools.session.door import door, door_code, door_lines
from portable_window_support import (
    WINDOW_PATH_MODEL, WINDOW_PATH_MOTION, fixture_facts, model_facts,
)


PORT_LINE_RE = re.compile(r"^\[PORT\] (?P<fields>.*)$")
PORT_PREFERENCE_FILE = "control-port"
PORT_PUBLISHED_FILE = "control-port.json"
PORT_TIMEOUT = 180


def port_line_fields(line):
    """[PORT] 行 -> {key: value}；带引号那一格原样留着。"""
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
    """跑包外副本：就地跑会把便携数据写进被测包。"""
    os.makedirs(work_root, exist_ok=True)
    copy = os.path.join(work_root, os.path.basename(os.path.abspath(root)))
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(os.path.abspath(root), copy)
    return copy


def run_script_at(port, code, read_timeout=PORT_TIMEOUT):
    """发一条 run_script 请求，读回那五格。"""
    return ask_json_at(port, {"type": "run_script", "code": code}, read_timeout=read_timeout)


def no_port_line(session, what):
    """没有端口行时唯一能说的那一条：进程退了吗、它留下了什么话。"""
    state = ("it was still running after %d s" % session.timeout if session.exit_code is None
             else "it exited with code %s" % session.exit_code)
    tail = " / ".join(session.blob().splitlines()[-6:])
    return "[FAIL] %s: the program never printed a port line (%s); its output ended with: %s" % (
        what, state, tail or "(nothing)")


def operator_code(name, params):
    return "import mmdm\nresult = %s" % door_code(name, params or {})


STATE_CODE = "import mmdm\nresult = mmdm.ops.state()"


def ask_json_at(port, request, read_timeout=PORT_TIMEOUT):
    """发紧凑 JSON 加 NUL 并读到 EOF；不能半关，否则答案会丢在传输里。"""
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

    def __init__(self, copy_root, work_root, argv=None, preference=None, env=None,
                 timeout=PORT_TIMEOUT):
        self.root = os.path.abspath(copy_root)
        self.work = os.path.abspath(work_root)
        os.makedirs(self.work, exist_ok=True)
        # 净化环境里便携数据根就在 exe 旁边。
        self.data = self.root
        if preference is not None:
            self.write_preference(preference)
        self.env = env if env is not None else common.purified_env()
        self.argv = list(argv if argv is not None else [])
        self.timeout = timeout
        self.proc = subprocess.Popen(
            [os.path.join(self.root, common.GUI_PACKAGE_NAME)] + self.argv,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.work, env=self.env,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        self.lines = []
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        self.port = None
        self.exit_code = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            fields = self._find_port_line()
            if fields is not None:
                if fields.get("listening") == "1":
                    self.port = int(fields.get("port", "0"))
                return
            if self.proc.poll() is not None:
                self.exit_code = self.proc.poll()
                return
            time.sleep(0.05)
        self.exit_code = self.proc.poll()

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
        except Exception:      # noqa: BLE001
            pass

    def _find_port_line(self):
        for line in self.lines:
            fields = port_line_fields(line)
            if fields is not None:
                return fields
        return None

    def ask_json(self, request, read_timeout=PORT_TIMEOUT):
        return ask_json_at(self.port, request, read_timeout)

    @staticmethod
    def connect_refused(port, timeout=5):
        """连那个端口必须是看得见的失败：拒绝返回 True，有人应答返回 False。"""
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
        except Exception:      # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:
                pass
        self._reader.join(timeout=10)
        if self.proc.stdout is not None:
            #  关掉自己起的管道，免得 unittest 报 ResourceWarning 弄脏输出。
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
    """判净化环境里 GUI 端口默认开且能答一条请求；返回 (rc, [行])。"""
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
            if session.stdout_line is None:
                lines.append(no_port_line(session, "control port"))
                return 2, lines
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
                       "the %s in the portable data directory reports the same number: %s"
                       % (PORT_PUBLISHED_FILE, port),
                       "the portable data directory has no %s (or the number does not match): %r"
                       % (PORT_PUBLISHED_FILE, published))
            if isinstance(port, int) and port > 1:
                response = run_script_at(port, "result = {'one': 1}")
                ok &= note(response.get("status") == "ok",
                           "one request went through and answered its five cells: status=%s result=%r message=%r"
                           % (response.get("status"), response.get("result"), response.get("message")),
                           "one request did not go through: %s"
                           % json.dumps(response, ensure_ascii=False)[:220])
                unknown = "no_such_operator_in_the_package_acceptance"
                refused = run_script_at(port, "import mmdm\nresult = getattr(mmdm.ops, %r)()" % unknown)
                ok &= note(refused.get("status") == "error" and unknown in str(refused.get("message") or ""),
                           "an unknown operator is one named error on that same wire: %s"
                           % str(refused.get("message"))[:140],
                           "the unknown operator was not an error: %s"
                           % json.dumps(refused, ensure_ascii=False)[:220])
    finally:
        if made:
            shutil.rmtree(work_root, ignore_errors=True)
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the control port is usable in the sanitized environment: on by default => connectable => one request goes through => an unknown operator is one named error")
    return 0, lines


def check_control_port_preference_off(root, work_root=None, timeout=PORT_TIMEOUT):
    """判偏好开关写成 off 后连接被看得见地拒绝；返回 (rc, [行])。"""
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
        with PackagedPort(copy, work_root, timeout=timeout) as on_session:
            taken = on_session.port
            if on_session.stdout_line is None:
                lines.append(no_port_line(on_session, "control port (positive control)"))
                return 2, lines
            ok = note(isinstance(taken, int) and taken > 1,
                      "positive control: opened as it is, the product reported a port number: %s" % taken,
                      "positive control: opening it as it is yields no connectable port number: %r" % (on_session.stdout_line or {}))
            listening_before, _why = (PackagedPort.connect_refused(taken)
                                      if isinstance(taken, int) and taken > 1 else (None, "no number"))
            ok &= note(listening_before is False,
                       "positive control: somebody really is listening on that port (so the failed connection below is the product behaviour): %s" % taken,
                       "the positive control broke down: nobody was listening on %s to begin with, so that arm judges nothing" % taken)
            on_session.close()
            # 硬结束会留下上一场的端口文件；判这一场之前先删掉。
            stale = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
            if os.path.isfile(stale):
                os.remove(stale)
        off_session = PackagedPort(copy, work_root, preference="off", timeout=timeout)
        try:
            reported = off_session.stdout_line or {}
            if off_session.stdout_line is None:
                lines.append(no_port_line(off_session, "control port (the preference switch off)"))
                return 2, lines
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


SESSION_LINE_RE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
DATA_ROOT_LINE_RE = re.compile(r"^\[INFO\] data root: (.+)$", re.M)
#: 这一族要起两个进程，所以界比上面两族宽。
HOST_PATH_TIMEOUT = 600
#: 连一个没人听的回环端口大约要两秒才回拒绝，不是立刻 RST，所以界放宽。
PORT_PROBE_TIMEOUT = 10
def packaged_script_problems(script, before_state, model, motion, brought, brought_motion, scrub):
    problems = []
    if script.get("status") != "ok":
        problems.append("a request did not run on the packaged host (status=%r message=%r): %s"
                        % (script.get("status"), script.get("message"),
                           one_line(json.dumps(script, ensure_ascii=False), 300)))
        return problems
    printed = printed_lines(script.get("stdout"))
    if as_count(printed.get("BONES")) != model["bones"]:
        problems.append("the script printed bones=%r while the asset says %s: that script is not"
                        " reading this host's session" % (printed.get("BONES"), model["bones"]))
    if as_count(printed.get("END")) != int(motion["end_frame"]):
        problems.append("the script printed max_key_frame=%r while the asset says %s for the motion this"
                        " criterion carried in" % (printed.get("END"), motion["end_frame"]))
    if os.path.normcase(str(printed.get("MODEL", ""))) != os.path.normcase(brought):
        problems.append("the script read the model %r while the criterion carried %s in: the script and this"
                        " criterion are not looking at the same session"
                        % (printed.get("MODEL", ""), brought))
    if str(printed.get("MOTION", "")).strip().lower() != "true":
        problems.append("the script read the session's has_motion as %r after %s was carried in and opened on it:"
                        " that session does not hold the motion this criterion brought"
                        % (printed.get("MOTION"), brought_motion))
    if as_count(printed.get("FRAME")) != scrub:
        problems.append("the script printed frame=%r while the scrub this criterion computed (from the motion's"
                        " end frame) is %d" % (printed.get("FRAME"), scrub))
    if as_count(before_state.get("frame")) == scrub:
        problems.append("the reading taken over the port before that script ran already stood on frame %r, the"
                        " very frame the script scrubbed to: 'the script moved the cursor' would judge nothing"
                        % (before_state.get("frame"),))
    return problems


def the_packaged_script(model, motion, scrub):
    return ("import mmdm\n"
            + door_lines(model, motion)
            + ("mmdm.ops.set_frame(frame=%d)\n"
               "answer = mmdm.ops.state()\n"
               "timeline = mmdm.ops.timeline()\n"
               "current = answer['model'] or {}\n"
               "print('BONES', current.get('bones'))\n"
               "print('FRAME', answer['frame'])\n"
               "print('END', timeline['max_key_frame'])\n"
               "print('MODEL', current.get('path'))\n"
               "print('MOTION', current.get('has_motion'))\n" % scrub))


def one_line(text, limit=400):
    """把输出压成一行，免得挤掉别的判据读数。"""
    return " | ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def printed_lines(text):
    found = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition(" ")
        if name.isupper():
            found[name] = value.strip()
    return found


def session_lines(blob):
    """[SESSION] 行 -> [{verb, fields, raw}]；带引号的字段可能切开，只报不判。"""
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
    """按计数读那一格；缺项或不是数就给 None，None 不是零。"""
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
    """返回 --data-dir 报出来的根；没说就是 None。"""
    match = DATA_ROOT_LINE_RE.search(blob or "")
    return match.group(1).strip() if match else None


def run_the_packaged_cli(exe, argv, cwd, env=None, timeout=HOST_PATH_TIMEOUT):
    try:
        proc = subprocess.run([exe] + list(argv), cwd=cwd,
                              env=env if env is not None else common.purified_env(),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", "cannot run %r: %s" % ([exe] + list(argv), exc)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def collect_the_host(cli, work_root, host, timeout=PORT_TIMEOUT):
    """按身份收自己起的宿主，绝不按裸 pid（pid 会被回收）；返回 (结局, 理由)。"""
    run_the_packaged_cli(cli, ["--session", "stop"], work_root, timeout=timeout)
    return process_identity.collect(host)


def check_the_windowless_host_in_a_purified_env(root, work_root=None, fixtures=None,
                                                timeout=HOST_PATH_TIMEOUT):
    """判解压出来的命令行程序能不能经端口当宿主；返回 (rc, [行])。"""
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
        scrub = max(1, int(motion["end_frame"]) // 2)
        if scrub >= int(motion["end_frame"]):
            scrub = max(1, int(motion["end_frame"]) - 1)
        port_file = os.path.join(copy, "config", PORT_PUBLISHED_FILE)
        lines.append("[INFO] the windowless host: working directory %s; the data root is the package's own copy (%s); the test model is carried in from outside the package (%d bones, sha256 %s)"
                     % (work_root, copy, model["bones"], model["sha256"][:12]))

        rc, blob, err = run_the_packaged_cli(cli, ["--data-dir"], work_root, timeout=timeout)
        raw += [blob, err]
        reported = reported_data_root(blob)
        note(rc == 0 and reported is not None and os.path.normcase(reported) == os.path.normcase(copy),
             "the data root is the package's own (the program reports %s)" % reported,
             "the program (rc=%d) reports the data root %r while the copy of the package is %s -- a package whose data root is not its own is not 'unpack and use': %s"
             % (rc, reported, copy, one_line(err or blob)))

        start_rc, start_out, start_err = run_the_packaged_cli(cli, ["--session", "start"], work_root,
                                                             timeout=timeout)
        raw += [start_out, start_err]
        starts = [entry for entry in session_lines(start_out) if entry["verb"] == "start"]
        start = starts[-1] if starts else None
        start_fields = (start or {}).get("fields") or {}
        host_port = as_count(start_fields.get("port"))
        host_pid = as_count(start_fields.get("pid"))
        host_record = (process_identity.of(
            host_pid, witness="the host printed this pid itself on its own pipe (the start line)")
            if host_pid else None)
        missing = [name for name in ("address", "port", "pid", "authentication")
                   if name not in start_fields]
        started_ok = note(start_rc == 0 and start is not None and not missing,
                          "--session start started a host and printed its port and pid: %s"
                          % ((start or {}).get("raw", "")),
                          "--session start printed no usable start line (rc=%d, stdout=%r, stderr=%r, missing fields=%r):"
                          " the unpacked command line program cannot hold a session"
                          % (start_rc, one_line(start_out, 200), one_line(start_err, 300), missing))
        if start is not None:
            started_ok &= note(isinstance(host_port, int) and 1 <= host_port <= 65535
                               and isinstance(host_pid, int) and host_pid > 0
                               and start_fields.get("authentication") == "none",
                               "the printed port %s and pid %s are numbers, and the line says authentication=%s"
                               % (start_fields.get("port"), start_fields.get("pid"),
                                  start_fields.get("authentication")),
                               "the line does not carry a usable port/pid/authentication: %s"
                               % one_line(start.get("raw", "")))
            started_ok &= note(start_fields.get("address") == common.LOOPBACK_ADDRESS,
                               "the line reports the loopback address",
                               "the line says address=%r while the wire speaks on %s"
                               % (start_fields.get("address"), common.LOOPBACK_ADDRESS))

        published = None
        if os.path.isfile(port_file):
            try:
                published = common.read_json(port_file)
            except (ValueError, OSError):
                published = None
        agrees = (isinstance(published, dict)
                  and str(published.get("port", "")) == str(host_port or "")
                  and str(published.get("pid", "")) == str(host_pid or "")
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
            answer = run_script_at(host_port, "result = {'one': 1}", read_timeout=timeout)
            raw.append(json.dumps(answer, ensure_ascii=False))
            note(answer.get("status") == "ok" and answer.get("result") == {"one": 1},
                 "one request went through that host and answered its five cells: result=%r"
                 % (answer.get("result"),),
                 "one request did not go through: %s"
                 % one_line(json.dumps(answer, ensure_ascii=False), 220))

            before = run_script_at(host_port, STATE_CODE, read_timeout=timeout)
            raw.append(json.dumps(before, ensure_ascii=False))
            before_state = before.get("result") if isinstance(before.get("result"), dict) else {}
            note(before.get("status") == "ok" and bool(before_state),
                 "the session can be read over the port before anything is loaded: model=%r models=%r"
                 % (before_state.get("model"), before_state.get("models")),
                 "the session readings cannot be read over the port (status=%r result=%r): %s"
                 % (before.get("status"), before.get("result"),
                    one_line(json.dumps(before, ensure_ascii=False), 220)))
            note(before_state.get("model") is None and before_state.get("models") == [],
                 "nothing is loaded in that reading yet (model=null, models=[]): the loading reading below has a baseline",
                 "the reading taken **before** the model was carried in already says model=%r models=%r: the loading reading below would judge nothing"
                 % (before_state.get("model"), before_state.get("models")))

            for name, params in door(brought):
                step = run_script_at(host_port, operator_code(name, params), read_timeout=timeout)
                raw.append(json.dumps(step, ensure_ascii=False))
                note(step.get("status") == "ok",
                     "the packaged host ran %s: %s" % (name, one_line(step.get("stdout", ""), 200)),
                     "%s was not green on the packaged host (status=%r message=%r): %s"
                     % (name, step.get("status"), step.get("message"),
                        one_line(json.dumps(step, ensure_ascii=False), 300)))

            after = run_script_at(host_port, STATE_CODE, read_timeout=timeout)
            raw.append(json.dumps(after, ensure_ascii=False))
            after_state = after.get("result") if isinstance(after.get("result"), dict) else {}
            after_model = after_state.get("model") if isinstance(after_state.get("model"), dict) else None
            note(after_model is not None and as_count(after_model.get("bones")) == model["bones"],
                 "reading the session over the port now says the model is in it: bones=%s"
                 " (the count the asset gives)" % model["bones"],
                 "the session reading after the load says model=%r while the asset says %s bones:"
                 " that model is not really in that session"
                 % (after_state.get("model"), model["bones"]))
            note(after_model is not None
                 and os.path.normcase(str(after_model.get("path", ""))) == os.path.normcase(brought),
                 "the session names the very file that was carried in from outside the package (%s)" % brought,
                 "the session names %r as its model while the criterion carried %s in: that is not the file this run fed it"
                 % (after_model.get("path") if after_model is not None else None, brought))

            before_script = run_script_at(host_port, STATE_CODE, read_timeout=timeout)
            raw.append(json.dumps(before_script, ensure_ascii=False))
            before_script_state = (before_script.get("result")
                                   if isinstance(before_script.get("result"), dict) else {})
            script = run_script_at(host_port, the_packaged_script(brought, brought_motion, scrub),
                                   read_timeout=timeout)
            raw.append(json.dumps(script, ensure_ascii=False))
            printed = printed_lines(script.get("stdout"))
            lines.append("[INFO] the script this host ran (load model + motion => scrub to frame %d => read the"
                         " session): its own reading says BONES=%s FRAME=%s END=%s"
                         % (scrub, printed.get("BONES"), printed.get("FRAME"), printed.get("END")))
            problems = packaged_script_problems(script, before_script_state, model, motion, brought,
                                               brought_motion, scrub)
            note(not problems,
                 "the packaged command line program ran a script over that same port, and that script's own"
                 " reading is this host's session (bones %s and max key frame %s from the asset, cursor"
                 " scrubbed to frame %d, and the port stood on frame %s before it ran)"
                 % (model["bones"], motion["end_frame"], scrub, before_script_state.get("frame")),
                 " | ".join(problems))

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
        if host_port:
            refused, why = PackagedPort.connect_refused(host_port, timeout=PORT_PROBE_TIMEOUT)
            note(refused, "after that gesture nobody is listening on 127.0.0.1:%s any more (%s)" % (host_port, why),
                 "127.0.0.1:%s still answers after --session stop (%s): the host did not go down" % (host_port, why))
            note(not os.path.isfile(port_file),
                 "the host left no %s behind on its way out" % PORT_PUBLISHED_FILE,
                 "the host is gone and %s is still there: a stale file sends the next reader to a port that no longer exists"
                 % port_file)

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
