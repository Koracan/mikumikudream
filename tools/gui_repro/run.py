#!/usr/bin/env python3
"""Walk the six steps the report names on one packaged build, then judge them.

    python tools/gui_repro/run.py --package new
    python tools/gui_repro/run.py --package old
    python tools/gui_repro/run.py --judge-only build/gui-repro/new

The window is a real one: the walk goes through the control port that window
publishes, so every call lands on the window's own thread and the beat between
two calls is the window's own clock. The pointer goes through the product's own
navigation entry (view_mouse), never through the desktop pointer: the machine
is shared. The texts of the widgets come from the accessibility tree (UI
Automation), which is what a screen reader sees; the picture comes from the
window's own screenshot operator.

Nothing here reads src/: the expectations come from the package's shipped
catalog and from the readings the package answers with.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PACKAGES = {
    "old": os.path.join(REPO, ".dsh", "old-dist", "MikuMikuDream-0.1.0-win64-portable"),
    "new": os.path.join(REPO, "build", "dist", "stage", "MikuMikuDream-0.1.0-win64-portable"),
}
MIKU = os.path.join(REPO, ".dsh", "tda", "miku.pmx")
LAMB = os.path.join(REPO, ".dsh", "lamb", "lamb-long.vmd")
EXE_NAME = "MikuMikuDream.exe"
PORT_FILE = os.path.join("config", "control-port.json")
WAIT_TRIES = 15

STEPS = [
    {"id": "1", "note": "the window as it opens", "session": "open", "uia": True, "shot": True},
    {"id": "2", "note": "the camera row clicked", "session": "camera_row", "uia": True, "shot": True},
    {"id": "3", "note": "miku.pmx imported", "session": "model", "uia": True, "shot": True},
    {"id": "3b", "note": "one beat after the import", "session": "observe", "shot": True, "wait_handed": True},
    {"id": "4", "note": "lamb-long.vmd imported", "session": "motion", "uia": True},
    {"id": "5", "note": "playing", "session": "play"},
    {"id": "6", "note": "paused after a moment of playing", "session": "pause", "shot": True, "idle": 0.9},
    {"id": "6a", "note": "the middle button pressed", "session": "press", "shot": True},
    {"id": "6b", "note": "the middle button dragged", "session": "drag", "shot": True},
    {"id": "6c", "note": "one beat after the drag", "session": "observe", "shot": True, "wait_handed": True},
    {"id": "7", "note": "one menu row triggered", "session": "menu_row", "uia": True},
]


class Refusal(Exception):
    pass


def port_of(package):
    try:
        with open(os.path.join(package, PORT_FILE), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def alive(pid):
    got = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True)
    return str(pid) in got.stdout


def launch(package):
    port = port_of(package)
    if port is not None and alive(int(port.get("pid", 0))):
        raise Refusal("a window of this package is already running (pid %s): close it first, this tool starts its own"
                      % port.get("pid"))
    path = os.path.join(package, PORT_FILE)
    if os.path.exists(path):
        os.remove(path)
    log = open(os.path.join(package, "gui-repro-host.log"), "w", encoding="utf-8")
    process = subprocess.Popen([os.path.join(package, EXE_NAME)], cwd=package, stdout=log, stderr=log)
    for _ in range(900):
        port = port_of(package)
        if port is not None and "pid" in port and alive(int(port["pid"])):
            return process, port
        if process.poll() is not None:
            raise Refusal("the window went away while it started (exit %s); see %s"
                          % (process.returncode, os.path.join(package, "gui-repro-host.log")))
        time.sleep(0.1)
    raise Refusal("the window never published a control port")


def stop(process, package):
    if process is not None and process.poll() is None:
        subprocess.run(["taskkill", "/F", "/PID", str(process.pid)], capture_output=True)
        for _ in range(100):
            if process.poll() is not None:
                break
            time.sleep(0.05)
    path = os.path.join(package, PORT_FILE)
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def ask(package, script, timeout=240):
    got = subprocess.run([sys.executable, os.path.join(package, "mcp", "mmdm-mcp.py"), "run", "--script", script,
                          "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=timeout)
    lines = got.stdout.strip().splitlines()
    if not lines:
        raise Refusal("the control port answered nothing (%s)" % (got.stderr.strip()[:400]))
    answer = json.loads(lines[-1])
    if answer.get("status") != "ok":
        raise Refusal("the script failed: %s" % (answer.get("message") or answer.get("stderr", ""))[:600])
    body = (answer.get("stdout") or "").strip().splitlines()
    if not body:
        raise Refusal("the script printed nothing (%s)" % (answer.get("stderr", "")[:400]))
    return json.loads(body[-1])


def a_step_script(out, step, shot, pointer):
    path = os.path.join(out, "step_%s.py" % step.replace("-", "_"))
    body = (
        "STEP = %r\n"
        "MIKU = %r\n"
        "LAMB = %r\n"
        "SHOT = %r\n"
        "POINTER_X = %r\n"
        "POINTER_Y = %r\n"
        "POINTER_DX = %r\n"
        "POINTER_DY = %r\n"
        "TEMPLATE = %r\n"
        "with open(TEMPLATE, encoding='utf-8') as handle:\n"
        "    exec(compile(handle.read(), TEMPLATE, 'exec'), globals())\n"
    ) % (step, MIKU, LAMB, shot, pointer[0], pointer[1], pointer[2], pointer[3],
         os.path.join(HERE, "session_actions.py"))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    return path


def uia(pid):
    got = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          os.path.join(HERE, "uia_window.ps1"), "-TargetPid", str(pid)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    text = (got.stdout or "").strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except ValueError:
        return []
    return parsed if isinstance(parsed, list) else [parsed]


def observe(package, out, pid, spec, pointer):
    name = spec["id"]
    shot = os.path.join(out, "step_%s.png" % name.replace("-", "_")) if spec.get("shot") else ""
    answer = ask(package, a_step_script(out, spec["session"], shot, pointer))
    elements = []
    if spec.get("uia"):
        elements = uia(pid)
        with open(os.path.join(out, "step_%s.uia.json" % name.replace("-", "_")), "w", encoding="utf-8") as handle:
            json.dump(elements, handle, ensure_ascii=False)
    answer["uia"] = elements
    answer["note"] = spec["note"]
    answer["id"] = name
    return answer


def handed(answer):
    ledger = ((answer.get("readings") or {}).get("viewport_ledger") or {}).get("data") or {}
    for cell in ("handovers", "uploads"):
        if ledger.get(cell) is not None:
            return ledger.get(cell)
    return 0


def wait_until(package, out, pointer, wanted, tries=WAIT_TRIES, breathe=0.2):
    """Poll a reading until it says yes; the breath is the window's own clock's room.

    A script owns the host's thread while it runs, so a window that keeps its
    clock still during a call makes progress only in the gaps between two polls.
    """
    seen = []
    for _ in range(tries):
        time.sleep(breathe)
        got = ask(package, a_step_script(out, "wait", "", pointer))
        seen.append(got)
        if wanted(got):
            return seen
    return seen


def drive(package, out):
    os.makedirs(out, exist_ok=True)
    process = None
    facts = {"package": package, "steps": [], "waits": {}}
    try:
        process, port = launch(package)
        pid = int(port["pid"])
        facts["pid"] = pid
        pointer = (0.0, 0.0, 0.0, 0.0)
        previous = None
        for spec in STEPS:
            if spec.get("idle"):
                time.sleep(spec["idle"])
            if spec.get("wait_handed") and previous is not None:
                baseline = handed(previous)
                facts["waits"][spec["id"]] = wait_until(package, out, pointer,
                                                        lambda got, base=baseline: (got.get("handed") or 0) > base)
            answer = observe(package, out, pid, spec, pointer)
            facts["steps"].append(answer)
            if spec["id"] == "1":
                window = (answer["readings"].get("window") or {}).get("data") or {}
                width = window.get("viewport_width") or 0
                height = window.get("viewport_height") or 0
                pointer = (width / 2.0, height / 2.0, width * 0.12, height * 0.10)
                facts["pointer"] = pointer
                parsed = __import__("window_facts").parse(answer["uia"])
                facts["viewport"] = parsed.get("viewport")
                facts["window_rect"] = parsed.get("window")
            previous = answer
    finally:
        stop(process, package)
    return facts


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", default="new", help="old, new, or the root of a portable package")
    parser.add_argument("--label", default="", help="the name this run is stored under")
    parser.add_argument("--out", default="", help="where the run is stored (default: build/gui-repro/<label>)")
    parser.add_argument("--judge-only", default="", help="judge an earlier run instead of driving one")
    args = parser.parse_args(argv)

    import checks

    if args.judge_only:
        with open(os.path.join(args.judge_only, "observations.json"), encoding="utf-8") as handle:
            return checks.report(json.load(handle))

    package = PACKAGES.get(args.package, args.package)
    if not os.path.isdir(package):
        print("no package at %s" % package)
        return 2
    label = args.label or (args.package if args.package in PACKAGES else os.path.basename(package))
    out = args.out or os.path.join(REPO, "build", "gui-repro", label)
    try:
        facts = drive(package, out)
    except Refusal as refusal:
        print("refused: %s" % refusal)
        return 2
    facts["label"] = label
    with open(os.path.join(out, "observations.json"), "w", encoding="utf-8") as handle:
        json.dump(facts, handle, ensure_ascii=False, indent=1)
    print("the run is in %s" % out)
    return checks.report(facts)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
