#!/usr/bin/env python3
"""Run the plugin's importer on a session of its own and read what it left.

Every arm is one import in the session of one mmdm python process: the session, the line the import printed
and the project it saved are that process's own answers. The plugins root goes on sys.path inside the driver, so the
plugin is the package its directory is named after, which is also what shows the importer needs nothing but the
operator table.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

def _module_scratch():
    # 五个 PMM 模块共用这份 helper，其中 test_125 与 test_127 都会写 long.pmm；并行跑时按模块各存一份，
    # 否则先写的那一条会被后写的那一条换掉。块进程从命令行拿到 --_module；直接跑某个模块时退回文件自己的名字。
    argv = sys.argv
    for at, arg in enumerate(argv):
        if arg == "--_module" and at + 1 < len(argv):
            return tmp_root.tmp_dir("pmm-import-" + os.path.splitext(os.path.basename(argv[at + 1]))[0])
    stem = os.path.splitext(os.path.basename(argv[0] if argv else ""))[0]
    if stem.startswith("test_"):
        return tmp_root.tmp_dir("pmm-import-" + stem)
    return tmp_root.tmp_dir("pmm-import-%d" % os.getpid())


TMP = _module_scratch()
os.makedirs(TMP, exist_ok=True)
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PLUGINS = os.path.join(ROOT, "plugins")
PENDULUM = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MARK = "[PMM] "

PREAMBLE = '''import contextlib
import io
import json
import os
import sys

MARK = sys.argv[1]
sys.path.insert(0, __PLUGINS__)
import mmdm


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params)["data"], "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else str(exc)}


def state():
    return mmdm.invoke_operator("state")["data"]


def run_import(path, use_say=False):
    from mmd_pmm import importer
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
        handle.write(source.replace("__PLUGINS__", repr(PLUGINS)))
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


def data_root_beside(label):
    """One writable data root carrying the program's own script tree: the window reads commands.py from there."""
    import shutil
    from gui_shell_support import gui_environment
    data = os.path.join(TMP, label)
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    exe_dir = os.path.dirname(os.path.abspath(gui_environment().exe))
    shutil.copytree(os.path.join(exe_dir, "python_scripts"), os.path.join(data, "python_scripts"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    if os.path.isdir(os.path.join(exe_dir, "i18n")):
        shutil.copytree(os.path.join(exe_dir, "i18n"), os.path.join(data, "i18n"))
    return data

