#!/usr/bin/env python3
"""test_115* 那一族共用的**起跑口、读数读法与臂**（唯一一份）。

拆自 tests/test_115_switching_and_resetting.py（1501 行）：那一族按「判的那一族」切成几份之后，
常量与读数读法（LOG/CELL 两行、步数账、sha256、把问题按名字收拢）、那几台**臂**（一台离屏控制
端口窗口、两条 timeline_dump、三条脚本入口）都收在这里 —— 一处事实一处来源，谁都不复制一份。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""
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
from test_13_gui_shell import gui_environment   # noqa: E402
from test_92_control_port import Port           # noqa: E402 —— 既有那个起窗口的 harness

import tmp_root                                 # noqa: E402

TMP = tmp_root.tmp_dir("t115-switching-and-resetting")

#: 那 64 位摘要的形态（点名要它的时候判一次：名字对了、值也得是 sha256）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 这一格的两个取值（期望值来自 session/preview_modes.h 那一份声明，不是被测代码自己造出来的）。
EXPORT = "export"
REAL_TIME = "real-time"
#: 世界的起点那两个答案（读数里出现的是这一对人话，不是枚举）。
START_FRAME = "start-frame"
CURRENT_STATE = "current-state"

#: 夹具（仓里那份小的单关节摆）：这一票判的不是资产。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#: 那一串走法（几条臂逐字相同）：站到 5（世界第一次走到它）、往回擦到 2（**实时那条路不重置世界**）、
#: 再站到 5（世界带着它自己的历史继续）。于是"实时那份在这一帧的字节"与"导出那份在这一帧的字节"不同。
WALK = (5, 2, 5)
DEEP = 5
#: 起始帧那条提示用的那个起点（>=1 才看得出来"它不是 0 那个默认值"）。
NAMED_START = 5

#: 那两条命令在命令日志里交出来的具名读数（判据按名字取值，不按位置、也不判措辞）。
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
#: 种子暂态那一族的读数（timeline_dump 交出来的那一份报告里那几格）。
WORLD_STEPS = "world_steps"
SEED_BLEND = "seed_preroll_blend_steps"
SEED_HOLD = "seed_preroll_hold_steps"
#: 世界落后游标那一格用的那一帧：只挪游标、世界还在原处（DEEP 就是那一串走法最后站的那一帧）。
LAG_FRAME = DEEP
#: 那三条重建判定各自的名字（导出那一侧唯一的一份实现给出来的）。
REASONS = ("frame-rewound", "world-inputs-changed", "same-frame-rerun")

#: 形状那一条读的两处：那条缝的调用点，与重置物理那一段的函数体。
TIMELINE_SOURCE = "src/session/timeline_world.cpp"
MACHINERY_SOURCE = "src/core/physics_stepper.h"
REBUILD_CALLS = (".request_rebuild(", "->request_rebuild(")
POLICY_HOST = "ExportWorldPolicy::apply"
RESET_HOST = "TimelineSession::reset_physics"
#: 重置那一段里**不许**出现的东西：任何"要不要重建"的判定（那是导出策略的回答）。
JUDGMENT_TOKENS = ("rebuild_reason(", "advance_world_policy(", "WorldRebuildReason", "starts_over(")
#: 公共结构里不许出现的模式名（这一族第一条判据的同一个名单；这里是它的一条浅显的钉子）。
MODE_TOKENS = ("kPreviewExport", "kPreviewRealTime", "WorldStartPoint", "start-frame", "current-state")

#: 脚本自己印出来的那两行（命令行日志那一行 / 这一跑读回来的那一格）。
LOG_PREFIX = "LOG "
CELL_PREFIX = "CELL "


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def fields(text):
    """一行里的 key=value 那几格（值里没有空格）—— 判据按名字取值，不按位置。"""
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
    """`<key>=<a>-><b>` 那一对（读不出来 ⇒ (None, None)）。"""
    raw = fields(text).get(key)
    if raw is None or "->" not in raw:
        return (None, None)
    left, right = raw.split("->", 1)
    try:
        return (int(left), int(right))
    except ValueError:
        return (None, None)


def log_line(answer):
    """这一跑**新增的会话账行**里的最后一行（= 最后那条命令自己的命令日志那一行）。

    控制端口那条 run_script 的答案里就有这一段切片（跑之前与跑完之后各读一次会话账，取那一段）：
    它从空开始，所以上一条命令的那一行不会流进来。
    """
    lines = answer.get("log")
    if not isinstance(lines, list) or not lines:
        return ""
    return str(lines[-1])


def printed_log_line(blob):
    """脚本自己印出来的那一行 LOG（命令行那条脚本入口：那一跑没有一份答案可读）。"""
    lines = [line[len(LOG_PREFIX):] for line in (blob or "").splitlines()
             if line.startswith(LOG_PREFIX)]
    return lines[-1] if lines else ""


def cell_line_fields(blob):
    """脚本自己印出来的那一行 CELL 读数（这一跑真的读回来的那一格）。"""
    for line in (blob or "").splitlines():
        if line.startswith(CELL_PREFIX):
            return fields(line[len(CELL_PREFIX):])
    return {}


def sha256_file(path):
    #   盘上那些字节的 sha256（唯一一份实现在 tools/hashing.py；只算字节，不做行尾归一化）。
    return hashing.sha256_file(path)


def problems_named(problems, token):
    return any(token in problem for problem in problems)



def bit_for_bit_problems(label, left, right, what):
    """两份点名读到的字节必须**逐位相同**。空 = 一致。"""
    if not left or not right:
        return ["%s: one of the two %s readings is empty (%r / %r): nothing was compared"
                % (label, what, str(left)[:16], str(right)[:16])]
    if left != right:
        return ["%s: the two %s readings differ: %s vs %s (this criterion compares those two, bit for bit)"
                % (label, what, str(left)[:16], str(right)[:16])]
    return []



def reset_lands_on_that_frame_problems(label, reset_sha, twin_sha):
    """重置落在游标那一帧上：这一帧的字节 = **一个在那一帧被种下的实时世界**的字节。空 = 一致。

    "世界落后游标"这件事在字节里看不出来，所以参照是**同一个世界的一份孪生**："一个从那一帧起跑的实时
    会话"（同一条开场声明、同一份夹具、第一次点名读就在那一帧 ⇒ 世界在那一帧被种下、中间那些帧一帧没跑）。
    两份逐位相同 ⇒ 重置就是"在这一帧重新种下"；"世界真的换了"由重置自己那份步数账读（落到 N、而且比之前小）。
    """
    return list(bit_for_bit_problems(label, reset_sha, twin_sha,
                                     "frame readings (the reset's frame and a real-time world seeded on it)"))

# ------------------------------------------------------------------ 那一台离屏控制端口窗口

PORT_SCRIPT_HEAD = "import mmdm\nimport os\n"


def run_port_script(port, code):
    """一条脚本请求：那一跑新增的会话账行由**答案**交回来（见 log_line），脚本不必自己去够。

    等的事件：**那条答案到达**（见 control_port_support.Port.ask_json）。它把两种结局分开：那条脚本
    跑完并答出来 / 端口没答就把这条连接收了（hand 回来的答案里缺东西，由调用方判）。票 05：不设界
    —— 那条答案永远不来时整块由 runner 那道停滞检测记未判定。
    """
    body = PORT_SCRIPT_HEAD + code + "\n"
    return port.ask_json({"op": "run_script", "script": body})



#: 那两条 timeline_dump 的臂（种子暂态那一族）与那一条"世界落后游标"的脚本臂：各建一次。
_DUMP_ARMS = {}
_RESET_AT_THE_CURSOR = {}
_SEEDED_AT_START = {}


#: 时间轴那条读数的启动器：**命令行那个程序**（不链 Qt，一次窗口冷启都不占）。
#: 票 04 换的就是它 —— 名字与参数逐字沿用那条入口，产物一个字节不变。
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
    """一次 timeline_dump：那一跑自己的 JSON 报告就是这里的读数来源（数据路径，没有常驻那一拍）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, tag + ".json")
    if os.path.isfile(path):
        os.remove(path)
    #   票 05：这一跑不设界 —— 等的是"这条命令真的跑完"（它的退出码与它写的那个 JSON 就是读数）。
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
    """那一跑（同一个夹具、同一串请求、只差 --preview）：读数就是它自己的 JSON 报告。只建一次。"""
    if preview not in _DUMP_ARMS:
        proc, data = run_timeline_dump("dump-" + preview, preview, str(LAG_FRAME))
        if proc.returncode != 0 or data is None:
            raise AssertionError("the %s timeline_dump arm did not run (rc=%d): %s"
                                 % (preview, proc.returncode, fold((proc.stdout or "") + (proc.stderr or ""))))
        _DUMP_ARMS[preview] = data
    return _DUMP_ARMS[preview]


#: "世界落后游标时重置"那一臂的脚本：先点名读一次让世界停在第 0 帧，**只挪游标**到 LAG_FRAME，再重置 ——
#: 于是种子必须落在游标那一帧上，而中间那些帧一帧都不跑。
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
    """那一条臂（只建一次）：世界落后游标时的重置 —— 那一行日志 + 两份骨矩阵（世界那一帧 / 重置那一帧）。"""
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


def the_real_time_world_seeded_at_start_arm():
    """**一个从 NAMED_START 那一帧起跑的实时会话**（第一次点名读就在那一帧）：重置那一族的孪生参照。只建一次。"""
    if "arm" not in _SEEDED_AT_START:
        arm = entry_arm("real-time-start-%d" % NAMED_START, REAL_TIME, NAMED_START, False)
        if arm["proc"].returncode != 0:
            raise AssertionError("the real-time world seeded at frame %d did not run (rc=%d): %s"
                                 % (NAMED_START, arm["proc"].returncode, fold(arm["blob"])))
        _SEEDED_AT_START["arm"] = arm
    return _SEEDED_AT_START["arm"]


#: "从会话一开始就在导出预览"那一臂：两种跑法（先跑哪一类）都要它，所以只建一次。
_FROM_THE_START = {}


def the_from_the_start_arm():
    if "arm" not in _FROM_THE_START:
        _FROM_THE_START["arm"] = entry_arm("export-from-the-start", EXPORT, None, True)
        arm = _FROM_THE_START["arm"]
        if arm["proc"].returncode != 0:
            raise AssertionError("the export-from-the-start arm did not run (rc=%d): %s"
                                 % (arm["proc"].returncode, fold(arm["blob"])))
    return _FROM_THE_START["arm"]


# ------------------------------------------------------------------ 那三条脚本入口的臂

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
    """一条脚本入口的一跑。-> CompletedProcess

    等的事件：**这个进程真的走掉了**（它的退出码就是读数）。票 05：不设界 —— 一个起不来的入口不会被
    "过 900 秒放弃"，而是那一块由 runner 那道停滞检测记未判定。
    """
    environment = gui_environment()
    process_env = dict(os.environ)
    process_env["PATH"] = environment.qt_bin + os.pathsep + process_env.get("PATH", "")
    process_env["QT_QPA_PLATFORM"] = "offscreen"
    for key, value in (env or {}).items():
        process_env[key] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=process_env, cwd=ROOT)


def entry_arm(tag, preview, start, walk):
    """一条脚本入口的臂：开场声明那一份 + 那一串走法 + 一份骨矩阵。读数就是这一跑自己的输出与那个文件。"""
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

