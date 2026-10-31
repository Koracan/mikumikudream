#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from control_port_support import run_code       # noqa: E402
from test_13_gui_shell import gui_environment   # noqa: E402

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t115-switching-and-resetting")

HEX64 = re.compile(r"^[0-9a-f]{64}$")

EXPORT = "export"
REAL_TIME = "real-time"
START_FRAME = "start-frame"
CURRENT_STATE = "current-state"

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

WALK = (5, 2, 5)
DEEP = 5
NAMED_START = 5

REBUILT = "world_rebuilt"
REQUESTS = "rebuild_requests"
REASON = "rebuild_reason"
REPLAYED = "replayed"
WORLD_FRAME = "world_frame"
STEPPER_STEPS = "stepper_steps"
WORLD_START = "world_start"
RESEEDED_AT = "reseeded_at"
HINT = "start_frame_hint"
START_FRAME_CELL = "start_frame"
EVALUATIONS = "evaluations"
WORLD_STEPS = "world_steps"
SEED_BLEND = "seed_preroll_blend_steps"
SEED_HOLD = "seed_preroll_hold_steps"
LAG_FRAME = DEEP
REASONS = ("no-snapshot", "world-inputs-changed", "same-frame-rerun")

#   原来这里还导出 timeline_world.cpp / physics_stepper.h 的路径与它们的名字表（源码锚点）。
#   读法换成读数后那两个判据搬进了 test_115_switching_and_resetting.py 的注释里：判什么、由谁接住。

LOG_PREFIX = "LOG "
CELL_PREFIX = "CELL "


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields(text):
    out = {}
    for piece in (text or "").replace("\n", " ").split():
        if "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        out[key] = value
    return out


def number_of(block, key, missing):
    value = block.get(key)
    if isinstance(value, bool) or value is None:
        return missing
    try:
        return int(value)
    except (TypeError, ValueError):
        return missing


def step_pair(text, key):
    raw = fields(text).get(key)
    if raw is None or "->" not in raw:
        return (None, None)
    left, right = raw.split("->", 1)
    try:
        return (int(left), int(right))
    except ValueError:
        return (None, None)


def result_of(answer):
    block = answer.get("result") if isinstance(answer, dict) else None
    return block if isinstance(block, dict) else {}


def ran(answer):
    return answer.get("status") == "ok"


def state_of(answer):
    state = result_of(answer).get("state")
    return state if isinstance(state, dict) else {}


def refused_of(answer):
    refused = result_of(answer).get("refused")
    return refused if isinstance(refused, dict) else {}


def log_line(answer):
    lines = result_of(answer).get("account")
    if not isinstance(lines, list) or not lines:
        return ""
    return str(lines[-1])


def printed_log_line(blob):
    lines = [line[len(LOG_PREFIX):] for line in (blob or "").splitlines()
             if line.startswith(LOG_PREFIX)]
    return lines[-1] if lines else ""


def cell_line_fields(blob):
    for line in (blob or "").splitlines():
        if line.startswith(CELL_PREFIX):
            return fields(line[len(CELL_PREFIX):])
    return {}


def sha256_file(path):
    # 盘上那些字节的 sha256 只算字节，不做行尾归一化
    return hashing.sha256_file(path)


def problems_named(problems, token):
    return any(token in problem for problem in problems)



def bit_for_bit_problems(label, left, right, what):
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left != right:
        return ["%s: the two %s readings differ: %s vs %s (this criterion compares those two, bit for bit)"
                % (label, what, str(left)[:16], str(right)[:16])]
    return []



def reset_lands_on_that_frame_problems(label, reset_sha, twin_sha):
    return list(bit_for_bit_problems(label, reset_sha, twin_sha,
                                     "frame readings (the reset's frame and a real-time world seeded on it)"))


PORT_SCRIPT_HEAD = "import mmdm\nimport os\n"
#   跑完之后的那一份会话状态由这次请求自己读进 result：不是另一条请求转手来的读数。
STATE_READ = "\nresult = {'state': mmdm.invoke_operator('state')['data']}\n"
#   一条动作在这里交回三样：它自己打的账行、它跑完之后的会话状态、以及它接住的拒绝（没有就是 None）。
ACTION_CALL = (
    "try:\n"
    "    found = mmdm.invoke_operator(%(name)s, **%(params)s)\n"
    "except BaseException as exc:\n"
    "    refused = {'kind': type(exc).__name__, 'exit_code': getattr(exc, 'exit_code', None),\n"
    "               'text': str(exc)}\n"
    "    account = []\n"
    "else:\n"
    "    refused = None\n"
    "    account = found['log']\n"
    "result = {'refused': refused, 'account': account,\n"
    "          'state': mmdm.invoke_operator('state')['data']}\n"
)


def run_port_script(port, code):
    return run_code(port.port, PORT_SCRIPT_HEAD + code + STATE_READ)


def run_an_action(port, name, params=None):
    return run_code(port.port, PORT_SCRIPT_HEAD + ACTION_CALL % {"name": repr(name),
                                                                "params": repr(dict(params or {}))})



_DUMP_ARMS = {}
_RESET_AT_THE_CURSOR = {}
_SEEDED_AT_START = {}
_RESET_FROM_THE_OPEN = {}


CLI = os.path.join(ROOT, "build", "mmdm.exe")
CLI_ENV = "MMDM_CLI_EXE"


def timeline_dump_exe():
    explicit = os.environ.get(CLI_ENV)
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$%s was given explicitly but it is not a file: %s (an explicit value that points at"
                             " nothing is a red, not a skip)" % (CLI_ENV, explicit))
    if os.path.isfile(CLI):
        return CLI
    raise unittest.SkipTest(
        "%s is missing (the timeline reading is an operator of the command line program now: this module reads"
        " its JSON report). how to get it: mise run build" % CLI)


def run_timeline_dump(tag, preview, scrub):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([timeline_dump_exe(), "timeline_dump", "--output", path, "--model", MODEL,
                           "--motion", MOTION, "--preview", preview, "--scrub", scrub],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ), cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def timeline_dump_arm(preview):
    if preview not in _DUMP_ARMS:
        proc, data = run_timeline_dump("dump-" + preview, preview, str(LAG_FRAME))
        if proc.returncode != 0 or data is None:
            raise AssertionError("the %s timeline_dump arm did not run (rc=%d): %s"
                                 % (preview, proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _DUMP_ARMS[preview] = data
    return _DUMP_ARMS[preview]


RESET_AT_THE_CURSOR_LINES = [
    "import mmdm",
    "import os",
    "out = os.environ['T115_OUT']",
    "tag = os.environ['T115_TAG']",
    "mmdm.invoke_operator('set_frame', frame=0)['data']",
    "mmdm.invoke_operator('appearance')['data']",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '-world-frame.jsonl'))['data']",
    "mmdm.invoke_operator('set_frame', frame=LAG_FRAME_VALUE)['data']",
    "reset = mmdm.invoke_operator('reset_physics')",
    "print('LOG ' + reset['log'][-1])",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '-reset-frame.jsonl'))['data']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL frame=%s world_frame=%s undo_depth=%s undo_cursor=%s'"
    " % (state['frame'], state['world_frame'], state['undo_depth'], state['undo_cursor']))",
]


def reset_at_the_cursor_arm():
    if "arm" not in _RESET_AT_THE_CURSOR:
        os.makedirs(TMP, exist_ok=True)
        tag = "reset-at-the-cursor"
        script = os.path.join(TMP, "arm-%s.py" % tag)
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(RESET_AT_THE_CURSOR_LINES).replace("LAG_FRAME_VALUE", str(LAG_FRAME)) + "\n")
        proc = run_script_entry(["python", "--script", script, "--model", MODEL, "--motion", MOTION,
                                 "--preview", REAL_TIME],
                                env={"T115_OUT": TMP, "T115_TAG": tag})
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            raise AssertionError("the reset-at-the-cursor arm did not run (rc=%d): %s"
                                 % (proc.returncode, fold(blob)))
        reset_path = os.path.join(TMP, tag + "-reset-frame.jsonl")
        world_path = os.path.join(TMP, tag + "-world-frame.jsonl")
        _RESET_AT_THE_CURSOR["arm"] = {
            "proc": proc, "blob": blob,
            "log": printed_log_line(blob),
            "cell": cell_line_fields(blob),
            "reset_path": reset_path, "world_path": world_path,
            "reset_sha256": sha256_file(reset_path) if os.path.isfile(reset_path) else "",
            "world_sha256": sha256_file(world_path) if os.path.isfile(world_path) else "",
        }
    return _RESET_AT_THE_CURSOR["arm"]


RESET_FROM_THE_OPEN_LINES = [
    "import mmdm",
    "import os",
    "out = os.environ['T115_OUT']",
    "tag = os.environ['T115_TAG']",
    "reset = mmdm.invoke_operator('reset_physics')",
    "print('LOG ' + reset['log'][-1])",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '-reset-frame.jsonl'))['data']",
]


#   同一个 reset 的第二段历史：这一次的会话就开在游标站着的那一帧上（世界的开场不同，reset 的那一帧相同）。
def the_reset_from_the_open_arm():
    if "arm" not in _RESET_FROM_THE_OPEN:
        os.makedirs(TMP, exist_ok=True)
        tag = "reset-from-the-open"
        script = os.path.join(TMP, "arm-%s.py" % tag)
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(RESET_FROM_THE_OPEN_LINES) + "\n")
        proc = run_script_entry(["python", "--script", script, "--model", MODEL, "--motion", MOTION,
                                 "--preview", REAL_TIME, "--start", str(NAMED_START)],
                                env={"T115_OUT": TMP, "T115_TAG": tag})
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            raise AssertionError("the reset-from-the-open arm did not run (rc=%d): %s"
                                 % (proc.returncode, fold(blob)))
        reset_path = os.path.join(TMP, tag + "-reset-frame.jsonl")
        _RESET_FROM_THE_OPEN["arm"] = {
            "proc": proc, "blob": blob,
            "log": printed_log_line(blob),
            "reset_path": reset_path,
            "reset_sha256": sha256_file(reset_path) if os.path.isfile(reset_path) else "",
        }
    return _RESET_FROM_THE_OPEN["arm"]


def the_real_time_world_seeded_at_start_arm():
    if "arm" not in _SEEDED_AT_START:
        arm = entry_arm("real-time-start-%d" % NAMED_START, REAL_TIME, NAMED_START, False)
        if arm["proc"].returncode != 0:
            raise AssertionError("the real-time world seeded at frame %d did not run (rc=%d): %s"
                                 % (NAMED_START, arm["proc"].returncode, fold(arm["blob"])))
        _SEEDED_AT_START["arm"] = arm
    return _SEEDED_AT_START["arm"]


_FROM_THE_START = {}


def the_from_the_start_arm():
    if "arm" not in _FROM_THE_START:
        _FROM_THE_START["arm"] = entry_arm("export-from-the-start", EXPORT, None, True)
        arm = _FROM_THE_START["arm"]
        if arm["proc"].returncode != 0:
            raise AssertionError("the export-from-the-start arm did not run (rc=%d): %s"
                                 % (arm["proc"].returncode, fold(arm["blob"])))
    return _FROM_THE_START["arm"]



ENTRY_LINES = [
    "import mmdm",
    "import os",
    "out = os.environ['T115_OUT']",
    "tag = os.environ['T115_TAG']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL preview=%s start=%s frame=%s' % (state['preview'], state['start_frame'], state['frame']))",
    "WALK",
    "mmdm.invoke_operator('dump_bones', output=os.path.join(out, tag + '.jsonl'))['data']",
    "state = mmdm.invoke_operator('state')['data']",
    "print('CELL preview=%s start=%s frame=%s' % (state['preview'], state['start_frame'], state['frame']))",
]


def run_script_entry(argv, env=None):
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    for key, value in (env or {}).items():
        process_env[key] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=process_env, cwd=ROOT)


def entry_arm(tag, preview, start, walk):
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "arm-%s.py" % tag)
    walk_code = "".join("mmdm.invoke_operator('set_frame', frame=%d)['data']\nmmdm.invoke_operator('appearance')['data']\n" % frame
                        for frame in WALK) if walk else ""
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(ENTRY_LINES).replace("WALK", walk_code) + "\n")
    argv = ["python", "--script", script, "--model", MODEL, "--motion", MOTION, "--preview", preview]
    if start is not None:
        argv += ["--start", str(start)]
    proc = run_script_entry(argv, env={"T115_OUT": TMP, "T115_TAG": tag})
    blob = (proc.stdout or "") + (proc.stderr or "")
    path = os.path.join(TMP, tag + ".jsonl")
    return {"proc": proc, "blob": blob, "path": path,
            "sha256": sha256_file(path) if os.path.isfile(path) else ""}

