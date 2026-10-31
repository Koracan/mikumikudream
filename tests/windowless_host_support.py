#!/usr/bin/env python3
import json
import os
import shutil
import socket
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# 这一块排在 import 之前是为了断环：test_133 要用下面 import 回来的实现，而它又要 import 这里的号


LOOPBACK = "127.0.0.1"
RESERVED_ON = "127.0.0.2"


class HeldNumber(object):

    def __init__(self, what, held_on):
        self.what = what
        self.held_on = held_on
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.bind((held_on, 0))
        except OSError as exc:
            self._socket.close()
            raise AssertionError("no number could be held on %s (%s): every number this module uses is "
                                 "held on a loopback address - that is not a thing to skip"
                                 % (held_on, exc))
        self.number = int(self._socket.getsockname()[1])

    def still_held(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((self.held_on, self.number))
        except OSError:
            return True
        probe.close()
        return False

    def hand_over(self, what):
        if not self.still_held():
            raise AssertionError(
                "the number %d this arm was about to hand over to %s is no longer held: it was free, so "
                "anyone on this box (another checkout's arm, another program) could have taken it "
                "instead" % (self.number, what))
        return self.number

    def release(self):
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.release()
        return False


def a_dead_number(what):
    return HeldNumber(what, LOOPBACK)


def a_number_for_a_child(what):
    return HeldNumber(what, RESERVED_ON)


from control_port_support import PUBLISHED_FILE, exchange      # noqa: E402
from test_133_the_first_windowless_host import (               # noqa: E402
    a_running_host, environment as host_environment)

import tmp_root                                                # noqa: E402

TMP = tmp_root.tmp_dir("t14-windowless-port")


class PortOnAHostWithNoWindow(object):

    def __init__(self, label, env=None):
        self.label = label
        self.data = os.path.join(TMP, label)
        shutil.rmtree(self.data, ignore_errors=True)
        os.makedirs(self.data)
        self._context = a_running_host(env=host_environment(MMDM_DATA_DIR=self.data, **(env or {})))
        host = self._context.__enter__()
        self.port = host.port
        self.pid = host.pid
        self.proc = host
        self.lines = []
        self.report = None
        # 那一行是 --session start 这个前台进程印的（不是宿主自己），所以它从 start 那一行取：
        # 与窗口那一台宿主的 stdout_line 是同一组格子。
        self.fields = dict(host.fields)

    @property
    def stdout_line(self):
        return self.fields

    @property
    def port_file(self):
        path = os.path.join(self.data, "config", PUBLISHED_FILE)
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def ask(self, request):
        return self.ask_raw(json.dumps(request).encode("utf-8"))

    def ask_raw(self, payload, half_close=False):
        return exchange(self.port, payload, half_close=half_close)

    def ask_json(self, request):
        body = self.ask_raw(json.dumps(request).encode("utf-8"))
        return json.loads(body.rstrip(b"\x00").decode("utf-8"))

    def silent_client(self, payload=b""):
        sock = socket.create_connection((LOOPBACK, self.port))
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
        self._context.__exit__(None, None, None)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False
