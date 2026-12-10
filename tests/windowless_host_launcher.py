#!/usr/bin/env python3
"""The host with no window: start it, read the line it prints, find its port, end it.

The flags that would change how it answers are cleared here, so a caller inherits one host shape and
does not spell a command line of its own.
"""
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.common import process_identity  # noqa: E402
from control_port_support import run_code             # noqa: E402
import operator_call_support  # noqa: E402
import product_exe  # noqa: E402
import tmp_root  # noqa: E402
MMDM = product_exe.cli()
TMP = tmp_root.tmp_dir("t133-windowless-host")
BUILD_DIR = os.path.dirname(MMDM)

SESSION_LINE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
PORT_FILE_NAME = "control-port.json"


def environment(**overrides):
    env = dict(os.environ)
    for name in ("MMDM_SESSION_HOST_PUBLISH", "MMDM_SESSION_SERVE_PORT", "MMDM_CONTROL_PORT_SEND_FAULT",
                 "MMDM_DATA_DIR", "MMDM_DATA_MODE", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT,
                          env=environment() if env is None else env)


def a_data_root(label):
    root = os.path.join(TMP, label)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    return root


def published_file(data):
    return data + "/config/" + PORT_FILE_NAME


def fold(text, limit=400):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def session_lines(text):
    found = []
    for line in (text or "").splitlines():
        match = SESSION_LINE.match(line.strip())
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


def exchange(port, payload):
    sock = socket.create_connection(("127.0.0.1", port))
    try:
        sock.sendall(payload + b"\x00")
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if b"\x00" in chunk:
                break
    finally:
        sock.close()
    body = b"".join(chunks)
    if not body:
        raise AssertionError("the port at 127.0.0.1:%d closed without answering" % port)
    return json.loads(body.split(b"\x00", 1)[0].decode("utf-8"))


def ask_the_port(port, request):
    return exchange(port, json.dumps(request).encode("utf-8"))


def port_answers(port):
    try:
        sock = socket.create_connection(("127.0.0.1", port))
    except OSError:
        return False
    sock.close()
    return True


def tasklist(*argv):
    return subprocess.run(["tasklist", *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stdout


def process_row(pid):
    if os.name != "nt":
        # 没有 tasklist 这一路：那个号的映像就在 /proc 里，读不到就是它已经不在了。
        try:
            image = os.readlink("/proc/%d/exe" % int(pid))
        except OSError:
            return None
        return [os.path.basename(image), str(pid)]
    out = tasklist("/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) >= 2 and cells[1] == str(pid):
            return cells
    return None


def process_image_name(pid):
    row = process_row(pid)
    return row[0] if row else ""


MODULE_LIKE = re.compile(r"\.(dll|exe|pyd|ocx|sys|drv|whl|winmd)$", re.IGNORECASE)


def process_modules(pid):
    out = tasklist("/M", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH")
    for line in (out or "").splitlines():
        cells = [cell.strip().strip('"') for cell in line.split(",")]
        if len(cells) < 3 or cells[1] != str(pid):
            continue
        names = [cell for cell in cells[2:] if MODULE_LIKE.search(cell)]
        return names
    return []


def await_gone(pid):
    while process_image_name(pid) != "":
        pass
    return True


def entry_answer(port, name, params=None, with_state=False):
    """One operator named once by the script; the cells below are what that script saw."""
    code = operator_call_support.prelude() + "seen = call(%r, **%r)\n" % (name, dict(params or {}))
    code += ("result['ok'] = seen['ok']\n"
             "result['data'] = seen.get('data')\n"
             "result['error'] = seen.get('raised')\n"
             "result['text'] = seen.get('text') or ''\n"
             "result['exit_code'] = seen.get('exit_code') if not seen['ok'] else 0\n")
    if with_state:
        code += "result['state'] = call('state')['data']\n"
    seen = (run_code(port.port, code) or {}).get("result") or {}
    if seen.get("ok"):
        return {"ok": True, "exit_code": 0, "refused": False, "log": [],
                "text": str(seen.get("error") or ""), "data": seen.get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}


class StartedHost(object):

    def __init__(self, line, env=None):
        self.line = line
        self.fields = line["fields"]
        self.port = int(self.fields["port"])
        self.pid = int(self.fields["pid"])
        self.env = env
        self.identity = process_identity.of(
            self.pid, witness="the host reported this pid itself on its own pipe (the start line)")

    def ask(self, request):
        return ask_the_port(self.port, request)

    def stop(self, **kwargs):
        kwargs.setdefault("env", self.env)
        return run_mmdm("--session", "stop", **kwargs)


@contextlib.contextmanager
def a_running_host(port=0, env=None):
    proc = run_mmdm("--session", "start", "--port", str(port), env=env)
    started = None
    lines = [line for line in session_lines(proc.stdout) if line["verb"] == "start"]
    if proc.returncode == 0 and lines:
        started = StartedHost(lines[-1], env)
    try:
        if started is None:
            raise AssertionError(
                "--session start did not print a start line: rc=%d stdout=%r stderr=%r"
                % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
        yield started
    finally:
        if started is not None:
            try:
                started.stop(env=env)
            except (OSError, subprocess.SubprocessError):
                pass
            process_identity.collect(started.identity)
