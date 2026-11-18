"""Drive one real MikuMikuDream window through its control port, with no synthetic input.

One window at a time. Never moves the pointer, never sends a keystroke: every step is an operator call,
and the only picture it takes is the one the window writes about itself.
"""

import argparse
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FIXTURES = os.path.join(REPO, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "append-keys.vmd")

#   One frame of two sessions every build must draw the same bytes: an empty one and one posed at frame 12
#   of that motion, both at 756x543, drawn through the render_frame operator.
BASELINE = {
    "empty": "6dbc050f3c6bb9ffd08ba29edd89a4996167375450fdbee91b9f49d22c592f4a",
    "posed": "8cad552d22db0dbcd62e17498a64e257069da7da667738b68a52bd4f2f9fb9a0",
}


def the_qt_root():
    """Where Qt lives: this checkout's .dsh, else the main checkout's (a worktree has none of its own)."""
    version = ("6.11.2", "msvc2022_64")
    for root in (REPO, the_main_checkout()):
        if root:
            candidate = os.path.join(root, ".dsh", "qt", version[0], version[1])
            if os.path.isdir(candidate):
                return candidate
    return os.path.join(REPO, ".dsh", "qt", version[0], version[1])


def the_main_checkout():
    """The main checkout a worktree belongs to: a plain checkout is its own, a linked one names its git dir in .git."""
    dot_git = os.path.join(REPO, ".git")
    if os.path.isdir(dot_git):
        return REPO
    if not os.path.isfile(dot_git):
        return REPO
    with io.open(dot_git, encoding="utf-8") as handle:
        line = handle.read().strip()
    if not line.startswith("gitdir:"):
        return REPO
    gitdir = os.path.abspath(os.path.join(REPO, line.split(":", 1)[1].strip()))
    common = os.path.join(gitdir, "commondir")
    if os.path.isfile(common):
        with io.open(common, encoding="utf-8") as handle:
            #   The common dir is the main checkout's .git, so the checkout is the directory that holds it.
            return os.path.abspath(os.path.join(gitdir, handle.read().strip(), ".."))
    return os.path.abspath(os.path.join(gitdir, "..", "..", ".."))


def a_quoted(text):
    return "'" + str(text).replace("\\", "/") + "'"


def a_field(line, name):
    """One name=value of a log line."""
    for word in str(line).replace("'", " ").split():
        if word.startswith(name + "="):
            return word.split("=", 1)[1]
    return ""


class TheWindow:
    """One window process and the port it publishes."""

    def __init__(self, exe, platform="windows", timeout=60.0):
        self.exe = os.path.abspath(exe)
        self.data_root = tempfile.mkdtemp(prefix="mmdm-window-")
        env = dict(os.environ)
        env["MMDM_DATA_DIR"] = self.data_root
        env["QT_QPA_PLATFORM"] = platform
        qt = os.environ.get("MMDM_QT_ROOT") or the_qt_root()
        env["PATH"] = os.path.join(qt, "bin") + os.pathsep + env.get("PATH", "")
        self.log = open(os.path.join(self.data_root, "gui.log"), "wb")
        self.proc = subprocess.Popen([self.exe, "--port", "0"], env=env,
                                     stdout=self.log, stderr=self.log)
        self.port = None
        entry = os.path.join(self.data_root, "config", "control-port.json")
        deadline = time.time() + timeout
        while time.time() < deadline:
            if os.path.isfile(entry):
                try:
                    with open(entry, encoding="utf-8") as handle:
                        self.port = json.load(handle)["port"]
                    break
                except Exception:
                    pass
            if self.proc.poll() is not None:
                raise SystemExit("the window exited before it published a port; see " + self.log.name)
            time.sleep(0.2)
        if self.port is None:
            raise SystemExit("the window never published a port; see " + self.log.name)

    def call(self, expression, timeout=120.0):
        """One operator call through the port. Returns the answer as a dict."""
        code = "import mmdm, json\n" \
               "print(json.dumps(mmdm.invoke_operator(" + expression + ")))"
        request = json.dumps({"type": "run_script", "code": code}, separators=(",", ":")).encode()
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        try:
            sock.sendall(request + b"\x00")
            blob = b""
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                blob += piece
        finally:
            sock.close()
        text = blob.decode("utf-8", "replace").strip("\x00")
        try:
            envelope = json.loads(text)
        except ValueError:
            return {"status": "error", "message": "unparseable answer: " + text[:400]}
        if envelope.get("status") == "ok" and envelope.get("stdout"):
            answer = envelope["stdout"].strip()
            braced = answer[answer.find("{"):] if "{" in answer else ""
            if braced:
                try:
                    return json.loads(braced)
                except ValueError:
                    pass
        return envelope

    def close(self):
        if self.proc.poll() is None:
            try:
                self.call("'close_window'", timeout=30.0)
            except Exception:
                pass
        try:
            self.proc.wait(timeout=60)
        except Exception:
            self.proc.kill()
        self.log.close()
        return self.proc.returncode


def the_walk(exe, shots, platform="windows"):
    """Open, import, select, scrub, play, type into a cell, close: one window, every step a call."""
    os.makedirs(shots, exist_ok=True)
    window = TheWindow(exe, platform=platform)
    failures = 0
    try:
        steps = [
            ("window", "'window'"),
            ("import", "'add_model', path=" + a_quoted(MODEL)),
            ("motion", "'open_motion', path=" + a_quoted(MOTION)),
            ("select", "'select_bone', index=1"),
            ("scrub", "'set_frame', frame=12"),
            ("play", "'play_pause'"),
            ("type", "'properties_field', component='px', phase='typing', text='0.5'"),
        ]
        for name, expression in steps:
            answer = window.call(expression)
            ok = bool(answer.get("ok", False))
            failures += 0 if ok else 1
            print("STEP %-7s %-4s %s" % (name, "ok" if ok else "FAIL",
                                         json.dumps(answer.get("data", answer))[:120]))
        picture = os.path.join(shots, "window.png")
        answer = window.call("'screenshot', path=" + a_quoted(picture))
        print("SHOT %s bytes=%s" % (picture, answer.get("data", {}).get("bytes")))
        failures += 0 if answer.get("ok") else 1
    finally:
        rc = window.close()
    print("EXITCODE: %d (0x%x)" % (rc if rc is not None else -1, (rc or 0) & 0xFFFFFFFF))
    return 0 if failures == 0 and rc == 0 else 1


def the_pictures(exe, out, canvas="756x543", platform="windows"):
    """Two frames through the render_frame operator, compared against the baselines."""
    os.makedirs(out, exist_ok=True)
    width, height = canvas.split("x")
    window = TheWindow(exe, platform=platform)
    failures = 0
    try:
        for name, calls in (("empty", []),
                            ("posed", ["'add_model', path=" + a_quoted(MODEL),
                                       "'select_bone', index=1",
                                       "'set_frame', frame=12"])):
            for expression in calls:
                window.call(expression)
            path = os.path.join(out, name + ".png")
            answer = window.call("'render_frame', output=" + a_quoted(path) +
                                 ", width=" + width + ", height=" + height)
            log = (answer.get("log") or [""])[-1]
            got, size = a_field(log, "sha256"), a_field(log, "bytes")
            want = BASELINE[name]
            same = got == want
            failures += 0 if same else 1
            print("%-5s %s %s B %s" % (name, got or "(none)", size or "?",
                                       "same" if same else "DIFFERS from " + want))
    finally:
        window.close()
    return 0 if failures == 0 else 1


def the_hang_rate(exe, runs, calls, label, platform="windows"):
    """Open, answer N calls, close: count the runs that never answer."""
    hung = 0
    for index in range(runs):
        started = time.time()
        try:
            window = TheWindow(exe, platform=platform, timeout=90.0)
        except SystemExit:
            hung += 1
            print("run %d: no window" % index)
            continue
        try:
            for at in range(calls):
                answer = window.call("'window'", timeout=20.0)
                #   A call that came back is an answer whether it judged yes or no; only a call that did not come back
                #   (the envelope's own status, or no answer at all) is the thing this verb counts.
                if answer.get("status", "ok") != "ok" or ("ok" not in answer and "status" not in answer):
                    hung += 1
                    print("run %d: call %d did not answer: %s" % (index, at, str(answer)[:120]))
                    break
        finally:
            window.close()
        print("run %d: %.2fs" % (index, time.time() - started))
    print("%s: %d/%d runs hung" % (label, hung, runs))
    return 0 if hung == 0 else 1


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", default="windows")
    parser.add_argument("--shots", default=os.path.join(HERE, "shots"))
    commands = parser.add_subparsers(dest="command", required=True)
    walk = commands.add_parser("walk")
    walk.add_argument("exe")
    pictures = commands.add_parser("pictures")
    pictures.add_argument("exe")
    pictures.add_argument("--canvas", default="756x543")
    hang = commands.add_parser("hang")
    hang.add_argument("exe")
    hang.add_argument("runs", type=int)
    hang.add_argument("calls", type=int)
    hang.add_argument("--label", default="hang")
    parsed = parser.parse_args(argv)
    if parsed.command == "walk":
        return the_walk(parsed.exe, parsed.shots, parsed.platform)
    if parsed.command == "pictures":
        return the_pictures(parsed.exe, parsed.shots, parsed.canvas, parsed.platform)
    return the_hang_rate(parsed.exe, parsed.runs, parsed.calls, parsed.label, parsed.platform)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
