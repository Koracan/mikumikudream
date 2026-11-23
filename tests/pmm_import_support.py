#!/usr/bin/env python3
"""Run the plugin's importer on a session of its own and read what it left.

Every arm is one import in the session of one mmdm python process: the session, the line the import printed
and the project it saved are that process's own answers. The plugin directory goes on sys.path inside the driver, which
is also what shows the importer needs nothing but the operator table.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("pmm-import")
os.makedirs(TMP, exist_ok=True)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PLUGIN = os.path.join(ROOT, "plugins", "mmd_pmm")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[PMM] "

PREAMBLE = '''import contextlib
import io
import json
import os
import sys

MARK = sys.argv[1]
sys.path.insert(0, __PLUGIN__)
import mmdm


def call(name, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(name, **params)["data"], "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else str(exc)}


def state():
    return mmdm.invoke_operator("state")["data"]


def run_import(path, use_say=False):
    import importer
    said = []
    printed = io.StringIO()
    failure = None
    with contextlib.redirect_stdout(printed):
        try:
            importer.import_project(path, say=said.append if use_say else None)
        except BaseException as exc:
            failure = str(exc)[:400]
    return {"printed": printed.getvalue(), "said": said, "failure": failure}


RECORDED = ("new_project", "add_model", "set_frame", "select_model", "open_motion", "open_camera",
            "switch_physics")
calls = []
_invoke = mmdm.invoke_operator


def spy(name, **params):
    answer = _invoke(name, **params)
    if name in RECORDED:
        calls.append({"name": name, "params": params, "data": answer.get("data")})
    return answer


mmdm.invoke_operator = spy


def report(payload):
    print(MARK + json.dumps(payload, sort_keys=True, ensure_ascii=False))
'''

ARMS = '''

arms = json.loads(sys.argv[2])
reading = {"arms": []}
for arm in arms:
    start = len(calls)
    call("new_project")
    outcome = run_import(arm["pmm"], use_say=bool(arm.get("say")))
    after = state()
    entry = {"pmm": arm["pmm"], "printed": outcome["printed"], "said": outcome["said"],
             "failure": outcome["failure"], "state": after, "calls": calls[start:]}
    if arm.get("project"):
        entry["saved"] = call("save_project", path=arm["project"], encoding="text")
    reading["arms"].append(entry)
report(reading)
'''

_COUNT = [0]


def _write(source):
    _COUNT[0] += 1
    path = os.path.join(TMP, "driver-%d-%d.py" % (os.getpid(), _COUNT[0]))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source.replace("__PLUGIN__", repr(PLUGIN)))
    return path


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


class Run(object):

    def __init__(self, command, code, stdout, stderr, reading, driver):
        self.command = command
        self.code = code
        self.stdout = stdout
        self.stderr = stderr
        self.reading = reading
        self.driver = driver

    @property
    def text(self):
        return (self.stdout or "") + (self.stderr or "")

    def arm(self, index):
        if self.reading is None:
            raise AssertionError("the driver printed no reading line (rc=%d): %s" % (self.code, fold(self.text)))
        return self.reading["arms"][index]


def run(body, arms=(), arguments=()):
    driver = _write(PREAMBLE + body)
    command = [MMDM, "python", driver, "--", MARK, json.dumps(list(arms), ensure_ascii=False)]
    command.extend(arguments)
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    reading = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            reading = json.loads(line[len(MARK):])
    return Run(command, done.returncode, done.stdout, done.stderr, reading, driver)


def import_arms(arms):
    return run(ARMS, arms)


def pmm_file(name, project):
    path = os.path.join(TMP, name)
    with open(path, "wb") as handle:
        handle.write(project.bytes())
    return path


def relative_model(pmx=PENDULUM):
    return os.path.relpath(pmx, TMP).replace(os.sep, "/")


def read_project(path):
    """一份工程文件里的文档：包装层只说格式，文档在 project 下面。"""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["project"]


def tracks(project, kind="bone_tracks"):
    return {track["name"]: track for track in project["scene"]["models"][0]["motion"][kind]}


def frames(track):
    return [key["frame"] for key in track["keys"]]


def key_at(track, frame):
    for key in track["keys"]:
        if key["frame"] == frame:
            return key
    return None


def plugin_data_root(label):
    import shutil
    from gui_shell_support import gui_environment
    data = os.path.join(TMP, label)
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    exe_dir = os.path.dirname(os.path.abspath(gui_environment().exe))
    shutil.copytree(os.path.join(exe_dir, "python_scripts"), os.path.join(data, "python_scripts"))
    if os.path.isdir(os.path.join(exe_dir, "i18n")):
        shutil.copytree(os.path.join(exe_dir, "i18n"), os.path.join(data, "i18n"))
    shutil.copytree(PLUGIN, os.path.join(data, "plugins", "mmd_pmm"), ignore=shutil.ignore_patterns("__pycache__"))
    return data


def fixture_candidates():
    import dsh_root
    return dsh_root.candidates(("lamb",), anchor=ROOT)


def real_fixture():
    import dsh_root
    place = dsh_root.dsh_root(("lamb",), anchor=ROOT)
    path = os.path.join(place, "miku-lamb.pmm") if place else None
    return path if path is not None and os.path.isfile(path) else None


def fixture_skip_reason():
    import dsh_root
    place = dsh_root.dsh_root(("lamb",), anchor=ROOT)
    wanted = os.path.join(place, "miku-lamb.pmm") if place else "<no .dsh/lamb>" + os.sep + "miku-lamb.pmm"
    lines = ["no MMD project at %s (the reading this case records was taken on a machine that has one)" % wanted,
             "     candidate paths for the .dsh/lamb asset (looked up in this order):"]
    for index, (label, path) in enumerate(fixture_candidates()):
        lines.append("       %d) %s -> %s (%s)" % (index + 1, path, "present" if os.path.isfile(path) else "absent",
                                                   label))
    lines.append("     how to complete it: this file is a locally made project (MikuMikuDance: load .dsh/tda/miku.pmx"
                 " and .dsh/lamb/lamb-long.vmd, save the project as .dsh/lamb/miku-lamb.pmm); it is not distributed")
    return "\n".join(lines)
