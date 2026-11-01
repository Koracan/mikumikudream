#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：删了 6 条。四条把读数造坏（身份格两个方向、什么都没改的那条命令却动了批、光标移动却让世界跑了、光标移动却答了世界的帧号）是弄坏内部读法的反证，红记在票 17 的注入表里；「没改任何东西的那条命令之后具名读数逐字节相同」与「那一拍的相位账没动」是同一件事；「两次没改动的命令之后窗口仍留着那一帧与那份读数」是同一件事在窗口路径上的重演。重新立的条件：那四条反证的坏法改成产品级（改盘上的字节或答案里的值）。
票 15a 改过：越界拒绝不再整句判，改成读它点名的 [start, end] 两个端点值，与这趟走到过的帧比（越界帧仍必须在那个区间外）。
票 06 改过：原来"点名一定把世界跑到游标那一帧"不再是事实 —— 算过的帧由帧缓存作答，世界停在它自己那一帧，
读数里 world_frame 就是它（那不是谎）。改判"点名交出来的是游标那一帧的那一份字节"：upload_frame 是游标、
批次的 sha256 是这一帧的那一份（这一趟里第二次点名同一帧必须一字不差），世界那一格只要求与"这一帧是谁答的"
一致：世界站在游标上，或者这一帧是这一趟里早就算过的那一帧而重放次数是 0。比原来多判了字节，不是弱化。
新增一条同形的：同一帧被点名两次，两次交出来的批次必须相同（这条走的就是缓存那一臂）。
票 03 改过：移动帧就是"把世界带到那一帧"，于是移动本身也会推世界（算过的帧仍由缓存作答、世界不动）。这条判据
里"移动帧不推世界"那两句改成"世界站在游标上，或者这一帧是这趟里早就算过的那一帧而重放次数是 0"，与点名那条
同一个口径；"什么都没改的那条命令"那一跑改成把游标移到它已经站的那一帧上（那才是真的什么都没改）。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import platform
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402
from door_support import door_script                  # noqa: E402
from test_13_gui_shell import gui_environment         # noqa: E402
from control_port_support import run_code             # noqa: E402
from test_92_control_port import Port                 # noqa: E402
import hashing                                       # noqa: E402

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t107-export-preview-replay")

REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
PHASES_OP = "phases"
APPEARANCE_COMMAND = "appearance"
BATCH_CELL = "upload_batch_sha256"
APPEARANCE_CELLS = ("upload_identity", BATCH_CELL, "upload_frame", "upload_indices", "upload_vertices")
WORLD_CELL = "world_frame"
CURSOR_CELL = "frame"

CURSOR_WALK = (5, 900, 100, 900, 200, 800, 900)
#   门开在这一帧上（资产事实：这一份动作从第 0 帧起）。
START_FRAME = 0
FAR_FRAME = 900
OUT_OF_RANGE_FRAME = 999999
#   探针这一次跑的脚本：一行 = 一次算子调用（票 07 的标签格式是"算子名 + 参数"）。
#   旁边那一列是同一个调用在失败消息里的短名字（说的是同一次调用，不读产品的任何一格）。
PROBE_FRAME_CALL = "mmdm.invoke_operator('set_frame', frame=5)"
PROBE_ORDINARY_CALLS = (("select_bone index=3", "mmdm.invoke_operator('select_bone', index=3)"),
                        ("select_bone index=4", "mmdm.invoke_operator('select_bone', index=4)"))
#   标签那一格（op 与 ok 之间）在脚本那条输入下是"算子名 + 参数"，可以带空格，所以读到 " ok=" 为止
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) ")
PHYSICS = re.compile(
    r"^\[PHYSICS\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) profile=(?P<profile>[^ ]+) "
    r"origin=(?P<origin>[^ ]+) substeps=(?P<substeps>[0-9]+) step_seconds=(?P<step_seconds>[^ ]+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?[0-9]+) "
    r"bones=(?P<bones>[0-9]+) pose=(?P<pose>[^ ]+)")
WORLD_CELLS = ("frame", "bones", "pose")
VIEWPORT = re.compile(r"^\[VIEWPORT\] window op (?P<index>[0-9]+) .*"
                      r"conclusion_batch_sha256=(?P<batch_sha256>[^ ]+) ")
UPLOAD_CELLS = ("upload_frame", "upload", "batch_sha256")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")
LIVE_RANGE = re.compile(r"\[start, end\] = \[(?P<low>-?\d+), (?P<high>-?\d+)\]")
EDIT_VERSION = re.compile(r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:(?P<edit>\d+)/")
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789
READ_FRAME = 5
READ_ARMS = ("the script face", "the operator entry")
EDIT_ARM = "a real edit"

BAKE_FIXTURE_MODEL = "assets/fixtures/chain-hang.pmx"
BAKE_FIXTURE_MOTION = "assets/fixtures/chain-hang.vmd"
BAKE_PROFILE = "profiles/stable.json"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def write_probe_script(lines):
    """探针的脚本落在本模块自己的临时目录里（票 07：--script 只收文件，不收行内源码）。"""
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    if not os.path.isfile(path):
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(scratch, path)
    return path


def differs(before, after, cells):
    problems = []
    for cell in cells:
        was = before.get(cell)
        now = after.get(cell)
        if was != now:
            problems.append("%s: %s was %r and is now %r" % ("one cell moved", cell, was, now))
    return problems


def edit_version_of(identity):
    match = EDIT_VERSION.match(str(identity or ""))
    return int(match.group("edit")) if match else None


def read_kept_problems(label, before, after):
    was = edit_version_of(before)
    now = edit_version_of(after)
    if was is None or now is None:
        return ["%s: the identity this read is judged on carries no edit version (%r -> %r)"
                % (label, before, after)]
    if now == was:
        return []
    return ["%s: naming a digest moved the identity's edit version from %d to %d (%r -> %r): the edit version"
            " is bumped by a WRITE, and a request that only names a digest writes nothing - with this cell"
            " moving, the frame cache and the upload de-duplication would call the same bytes another batch"
            " only because somebody read a digest in between"
            % (label, was, now, before, after)]


def edit_moved_problems(label, before, after):
    was = edit_version_of(before)
    now = edit_version_of(after)
    if was is None or now is None:
        return ["%s: the identity this edit is judged on carries no edit version (%r -> %r)"
                % (label, before, after)]
    if now > was:
        return []
    return ["%s: the edit changed the edit data and the identity's edit version stayed at %d (it was %d)"
            " (%r -> %r): the cell that says WHICH edit data these bytes belong to did not move, so the frame"
            " cache and the upload de-duplication would keep answering with the bytes of the old batch"
            % (label, now, was, before, after)]


def delta_of(before, after):
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


def replay_of(delta):
    if not isinstance(delta, dict) or not isinstance(delta.get(REPLAY_PHASE), dict):
        return None
    calls = delta[REPLAY_PHASE].get(CALLS_KEY)
    return calls if isinstance(calls, int) and not isinstance(calls, bool) else None


def cursor_problems(label, before, after):
    """移动帧之后世界与游标的关系：世界跑到了那一帧上，或者这一帧由缓存作答、世界一步没动。

    票 03 之前这里判的是"移动帧不许碰世界"；移动帧现在就是"把世界带到那一帧"，留下的另一条路是缓存答得了
    的那一帧（这一趟里早就算过），那条路上重放次数是 0。
    """
    problems = []
    cursor = after.get(CURSOR_CELL)
    if cursor != after.get("target"):
        problems.append("%s: the cursor was supposed to stand on frame %r and the answer says %r"
                        % (label, after.get("target"), cursor))
    world = after.get(WORLD_CELL)
    if world == cursor:
        return problems
    replay = after.get("replay")
    if cursor in (after.get("earlier") or ()) and replay == 0:
        return problems
    problems.append("%s: the cursor stands on frame %r while the world stands on frame %r (it was on %r before"
                    " the move) and %s replayed %r time(s): a move either carries the world to the frame it names"
                    " or leaves it exactly where it stood because the cache answers that frame (%s)"
                    % (label, cursor, world, before.get(WORLD_CELL), REPLAY_PHASE, replay,
                       json.dumps(after.get("delta"))))
    return problems


def named_run_problems(label, after):
    """点名之后交出来的必须是游标那一帧的那一份字节。

    原来判的是"点名之后世界一定跑到游标那一帧"。帧缓存从"记一帧的水印"改成"记一帧的姿态与蒙皮"之后这句
    话不再是事实：算过的帧由缓存作答，世界停在它自己那一帧（那是它的真实位置，world_frame 那一格就是它）。
    改形后判的三件事比以前多一件：游标那一格、upload_frame 是游标那一帧、交出来的批次的 sha256 是这一帧
    这一次的一字不差那一份（同一帧两趟交出来的必须相同）；世界那一格只要求它与"这一帧是谁答的"一致——
    要么世界站在游标上（它跑过去了），要么这一帧是这一趟里早就算过的那一帧，而那一趟重放次数是 0。
    """
    problems = []
    cursor = after.get(CURSOR_CELL)
    cells = after.get("cells") or {}
    batch = cells.get(BATCH_CELL)
    replay = after.get("replay")
    earlier = after.get("earlier") or {}
    if after.get("upload_frame") != cursor:
        problems.append("%s: the named read answered upload_frame=%r while the cursor stands on frame"
                        " %r" % (label, after.get("upload_frame"), cursor))
    if not batch:
        problems.append("%s: the named read answered no upload batch at all: %s"
                        % (label, json.dumps(cells, sort_keys=True)))
        return problems
    if cursor in earlier and earlier[cursor] != batch:
        problems.append("%s: frame %r was handed over as %r earlier in this walk and as %r now: the same frame is"
                        " not the same bytes twice" % (label, cursor, earlier[cursor], batch))
    world = after.get(WORLD_CELL)
    if world == cursor:
        already_there = after.get("world_before") == cursor
        if not isinstance(replay, int) or (replay != 0 if already_there else replay <= 0):
            problems.append("%s: naming it answered for frame %r while the world stood on frame %r and"
                            " %s replayed %r time(s) of %s: naming is what runs the world to the frame the"
                            " cursor stands on, and only when it is not there yet (state=%s)"
                            % (label, cursor, after.get("world_before"),
                               "it" if already_there else "it should have", replay, REPLAY_PHASE,
                               json.dumps(after.get("state"))))
    elif cursor in earlier:
        if isinstance(replay, int) and replay != 0:
            problems.append("%s: the frame %r was answered without the world (%s replayed %r time(s)): a frame"
                            " the cache answers is not a frame the world runs to"
                            % (label, cursor, REPLAY_PHASE, replay))
    else:
        problems.append("%s: naming it answered frame %r while the world stands on frame %r, and this frame was"
                        " never computed in this walk: neither the world nor the cache produced it (state=%s)"
                        % (label, cursor, world, json.dumps(after.get("state"))))
    return problems


def bake_problems(label, report):
    problems = []
    if report.get("returncode") != 0:
        problems.append("%s: the command line bake did not conclude (rc=%r): %s"
                        % (label, report.get("returncode"), fold(report.get("text"))))
        return problems
    timeline = report.get("timeline") or {}
    physics = report.get("physics") or {}
    start = timeline.get("start")
    end = timeline.get("end")
    frames = timeline.get("frames")
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(frames, int):
        problems.append("%s: the manifest carries no frame range (%r)"
                        % (label, json.dumps(timeline)))
    elif frames != end - start + 1:
        problems.append("%s: the manifest says frames %s..%s (%r frame(s), the range is %r) - the bake"
                        " is supposed to run every frame of the range it was asked for"
                        % (label, start, end, frames, end - start + 1))
    if not physics.get("profile_name") or not isinstance(physics.get("substeps"), int):
        problems.append("%s: the manifest carries no physics block of its own (%r): the bake brings its"
                        " own world, it does not borrow anybody's" % (label, json.dumps(physics)))
    elif physics.get("start_frame") != start:
        problems.append("%s: the world is seeded at frame %r while the bake starts at %r"
                        % (label, physics.get("start_frame"), start))
    outputs = report.get("outputs") or []
    product = outputs[0] if outputs else {}
    written = report.get("product_sha256")
    if not product.get("sha256"):
        problems.append("%s: the manifest names no product (%r)" % (label, json.dumps(outputs)))
    elif written != product.get("sha256"):
        problems.append("%s: the product on disk has sha256 %r while the manifest says %r"
                        % (label, written, product.get("sha256")))
    printed = report.get("printed_sha256")
    if printed and printed != product.get("sha256"):
        problems.append("%s: the run printed product sha256 %r while the manifest says %r"
                        % (label, printed, product.get("sha256")))
    return problems


class InExportPreviewNothingReplaysUnlessSomeoneNamesItTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t107-replay")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        answer = cls.run_script(door_script(cls.model, cls.motion))
        if answer.get("status") != "ok":
            raise AssertionError("the door did not run: %s" % fold(json.dumps(answer)))
        cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")

        #   什么都没改的那条命令：把游标移到它已经站着的起始帧上（门开在它上面），以及一次选骨。
        cls.quiet = [cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % START_FRAME),
                     cls.bracket("mmdm.invoke_operator('select_bone', index=2)['data']")]
        cls.named_before = cls.named_cells()
        cls.between = cls.run_script("mmdm.invoke_operator('select_bone', index=2)['data']")
        cls.named_after = cls.named_cells()

        cls.walk = []
        #   这一趟里每一帧第一次交出来的是哪一批字节：同一帧第二次被点名时，交出来的必须一字不差是它。
        cls.batches = {}
        seen = set()
        for target in CURSOR_WALK:
            before = cls.snapshot()
            cursor = cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % target)
            cursor["target"] = target
            cursor["before"] = before
            #   这一趟里在这之前已经走过的那几帧：缓存答得了的那一臂只能落在它们上面。
            cursor["earlier"] = tuple(sorted(seen))
            seen.add(target)
            named = cls.bracket("mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND)
            named["target"] = target
            named["cells"] = cls.named_cells()
            named["upload_frame"] = (named["cells"] or {}).get("upload_frame")
            named["world_before"] = cursor["world"]
            named["earlier"] = dict(cls.batches)
            cls.batches.setdefault(target, (named["cells"] or {}).get(BATCH_CELL))
            cls.walk.append((cursor, named))

        cls.out_of_range_before = cls.snapshot()
        cls.out_of_range = cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % OUT_OF_RANGE_FRAME)
        cls.out_of_range_after = cls.snapshot()

        cls.settled = cls.bracket("mmdm.invoke_operator('%s')['data']" % APPEARANCE_COMMAND)

        cls.probe = cls.run_probe()

        cls.bake = cls.run_bake()

        cls.readings = {}
        cls.run_script("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.bracket("mmdm.invoke_operator('set_frame', frame=%d)['data']" % READ_FRAME)
        command_arm = cls.readings[READ_ARMS[0]] = {}
        command_arm["before_identity"] = cls.identity_text()
        command_arm["before_digest"] = cls.named_digest("DIGEST")
        command_arm["after_identity"] = cls.identity_text()
        command_arm["after_digest"] = cls.named_digest("DIGEST")
        operator_arm = cls.readings[READ_ARMS[1]] = {}
        operator_arm["before_identity"] = cls.identity_text()
        operator_arm["answer"] = cls.run_script(
            "try:\n"
            "    result['answer'] = mmdm.invoke_operator('content_digest', scope='edit_data')\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n")
        operator_arm["after_identity"] = cls.identity_text()
        edit_arm = cls.readings[EDIT_ARM] = {}
        edit_arm["before_identity"] = cls.identity_text()
        edit_arm["before_digest"] = cls.named_digest("DIGEST")
        edit_arm["edit"] = cls.run_script("mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']"
                                          % (EDIT_COMPONENT, EDIT_VALUE))
        edit_arm["after_identity"] = cls.identity_text()
        edit_arm["after_digest"] = cls.named_digest("DIGEST")
        for label, arm in sorted(cls.readings.items()):
            print("[T107] %s: identity %s -> %s" % (label, arm["before_identity"], arm["after_identity"]))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code)

    @classmethod
    def phases(cls):
        answer = cls.run_script("result['phases'] = mmdm.execute_operator('phases')['data']")
        block = (answer.get("result") or {}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def snapshot(cls):
        answer = cls.run_script("result['state'] = mmdm.invoke_operator('state')['data']")
        state = (answer.get("result") or {}).get("state") or {}
        return {"state": state, CURSOR_CELL: state.get(CURSOR_CELL),
                WORLD_CELL: state.get(WORLD_CELL)}

    @classmethod
    def bracket(cls, code):
        before = cls.phases()
        answer = cls.run_script("try:\n"
                                "    result['answer'] = %s\n"
                                "except Exception as exc:\n"
                                "    result['error'] = type(exc).__name__\n"
                                "    result['text'] = str(exc)\n"
                                "result['state'] = mmdm.invoke_operator('state')['data']\n" % code)
        after = cls.phases()
        seen = answer.get("result") or {}
        state = seen.get("state") or {}
        delta = delta_of(before, after)
        record = {"code": code, "answer": answer, "delta": delta, "state": state,
                  "error": seen.get("error"), "text": seen.get("text") or "",
                  CURSOR_CELL: state.get(CURSOR_CELL), WORLD_CELL: state.get(WORLD_CELL),
                  "cursor": state.get(CURSOR_CELL), "world": state.get(WORLD_CELL),
                  "replay": replay_of(delta), "upload_frame": None}
        print("[T107] bracket %-34s error=%-22s cursor=%-5s world=%-5s replay=%-4s %s"
              % (code, record["error"], record["cursor"], record["world"],
                 record["replay"], json.dumps(delta)))
        return record

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s" % (marker, fold(json.dumps(answer))))

    @classmethod
    def identity_text(cls):
        answer = cls.run_script("import json\nprint('IDENTITY',"
                                " json.dumps(mmdm.invoke_operator('appearance')['data'], sort_keys=True))")
        return str(cls.printed(answer, "IDENTITY").get("upload_identity") or "")

    @classmethod
    def named_digest(cls, mark):
        answer = cls.run_script("import json\nprint(%r,"
                                " json.dumps(mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')['data'],"
                                " sort_keys=True))" % mark)
        return str(cls.printed(answer, mark).get("digest_value") or "")

    @classmethod
    def named_cells(cls):
        answer = cls.run_script("import json\nprint('NAMED', json.dumps(mmdm.invoke_operator('%s')['data'],"
                                " sort_keys=True))" % APPEARANCE_COMMAND)
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith("NAMED "):
                cells = json.loads(line[6:])
                return {name: cells.get(name) for name in APPEARANCE_CELLS}
        raise AssertionError("the named request printed no answer: %s" % fold(json.dumps(answer)))

    @classmethod
    def run_probe(cls):
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        ops = door_script(cls.model, cls.motion).splitlines() + [PROBE_FRAME_CALL]
        ops += [line for _label, line in PROBE_ORDINARY_CALLS]
        argv = [environment.exe, "python", "--profile", "stable",
                "--script", write_probe_script(ops)]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
        steps, physics = {}, {}
        for line in (proc.stdout or "").splitlines():
            stepped = STEP.match(line.strip())
            if stepped is not None:
                steps[int(stepped.group("index"))] = stepped.groupdict()
            batch = VIEWPORT.match(line.strip())
            if batch is not None:
                steps.setdefault(int(batch.group("index")), {})["batch_sha256"] = batch.group("batch_sha256")
            physical = PHYSICS.match(line.strip())
            if physical is not None:
                physics[int(physical.group("index"))] = physical.groupdict()
        report = {"ops": ops, "returncode": proc.returncode, "text": proc.stdout + proc.stderr,
                  "steps": steps, "physics": physics}
        print("[T107] probe rc=%r ops=%s" % (proc.returncode, json.dumps(ops)))
        for index in sorted(set(steps) | set(physics)):
            print("[T107]   op %d %s" % (index, (steps.get(index) or {}).get("op")))
            print("[T107]     step   %s"
                  % json.dumps({name: (steps.get(index) or {}).get(name)
                                for name in UPLOAD_CELLS}))
            print("[T107]     world  %s"
                  % json.dumps({name: (physics.get(index) or {}).get(name) for name in WORLD_CELLS}))
        return report

    @classmethod
    def run_bake(cls):
        output = os.path.join(TMP, "bake")
        os.makedirs(output, exist_ok=True)
        argv = [os.path.join(ROOT, "build", "mmdm.exe"), "bake",
                "--model", BAKE_FIXTURE_MODEL, "--motion", BAKE_FIXTURE_MOTION,
                "--profile", BAKE_PROFILE, "--output-dir", output]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
        report = {"argv": argv, "returncode": proc.returncode, "text": proc.stdout + proc.stderr}
        printed = re.search(r"sha256 ([0-9a-f]{64})", proc.stdout or "")
        if printed is not None:
            report["printed_sha256"] = printed.group(1)
        manifest_path = os.path.join(output, "manifest.json")
        print("[T107] bake rc=%r output=%s" % (proc.returncode, output))
        for line in (proc.stdout or "").splitlines():
            if line.startswith("[OK] bake") or line.startswith("[FAIL] bake"):
                print("[T107]   %s" % line.strip())
        if not os.path.isfile(manifest_path):
            report["timeline"], report["physics"], report["outputs"] = {}, {}, []
            return report
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        report["timeline"] = manifest.get("timeline") or {}
        report["physics"] = manifest.get("physics") or {}
        report["outputs"] = manifest.get("outputs") or []
        print("[T107]   manifest timeline=%s physics=%s"
              % (json.dumps(report["timeline"]),
                 json.dumps({name: report["physics"].get(name)
                             for name in ("profile_name", "substeps", "start_frame")})))
        for product in report["outputs"]:
            written = os.path.join(output, os.path.basename(product.get("path") or ""))
            if os.path.isfile(written):
                report["product_sha256"] = hashing.sha256_file(written)
            print("[T107]   product %s bytes=%r sha256=%s on-disk=%s"
                  % (product.get("path"), product.get("bytes"), product.get("sha256"),
                     report.get("product_sha256")))
        return report


    def test_naming_a_digest_does_not_move_the_identity_cell(self):
        problems = []
        for label in READ_ARMS:
            arm = self.readings[label]
            problems += read_kept_problems("naming a digest through %s" % label,
                                           arm["before_identity"], arm["after_identity"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_digest_of_the_same_bytes_is_bit_for_bit_the_same(self):
        arm = self.readings[READ_ARMS[0]]
        print("[T107] the two named digests around a read: %s -> %s"
              % (arm["before_digest"], arm["after_digest"]))
        for value in (arm["before_digest"], arm["after_digest"]):
            self.assertRegex(value, HEX64, "a named digest is not a sha256: %r" % (value,))
        self.assertEqual(arm["before_digest"], arm["after_digest"],
                         "reading a digest changed the digest of the same bytes: the two named requests"
                         " answered %r and %r" % (arm["before_digest"], arm["after_digest"]))
        answer = self.readings[READ_ARMS[1]]["answer"]
        self.assertIn("answer", answer.get("result") or {},
                      "the operator entry did not run: %s" % fold(json.dumps(answer)))

    def test_a_real_edit_moves_the_identity_cell(self):
        arm = self.readings[EDIT_ARM]
        print("[T107] the edit: named digest %s -> %s" % (arm["before_digest"], arm["after_digest"]))
        self.assertEqual((arm["edit"] or {}).get("status"), "ok",
                         "the edit did not run: %s" % fold(json.dumps(arm["edit"])))
        problems = edit_moved_problems("a real edit", arm["before_identity"], arm["after_identity"])
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertNotEqual(arm["before_digest"], arm["after_digest"],
                            "that edit was supposed to change a value, yet the two named digests are the"
                            " same (%s): the control above would spin on nothing" % arm["after_digest"])

    def test_a_cursor_move_brings_the_world_to_that_frame(self):
        print("[T107] the premise: %s, %s cpu(s), offscreen window, the real fixtures (%s / %s)"
              % (platform.platform(), os.cpu_count(), os.path.basename(self.model),
                 os.path.basename(self.motion)))
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            cursor, _named = self.walk[index]
            problems += cursor_problems("moving the cursor to frame %d" % target, cursor["before"],
                                        cursor)
        self.assertEqual(problems, [], "\n".join(problems))
        far = self.walk[1][0]
        print("[T107] the far cursor move: cursor=%r world=%r replay=%r (was world=%r)"
              % (far["cursor"], far["world"], far["replay"],
                 (far["before"].get("state") or {}).get(WORLD_CELL)))
        self.assertEqual(far["world"], far["cursor"],
                         "the far cursor move left the world on frame %r while the cursor stands on frame %r:"
                         " a frame nothing had computed yet is a frame the move runs the world to"
                         % (far["world"], far["cursor"]))
        stood_still = [step[0] for step in self.walk if step[0]["world"] != step[0]["cursor"]]
        self.assertTrue(stood_still,
                        "every move in this walk ran the world (%r): the other half - a frame the cache answers,"
                        " where the world stays where it stood - was never judged" % (CURSOR_WALK,))
        for record in stood_still:
            print("[T107] the cache answered frame %r: world stayed on %r, replay=%r"
                  % (record["cursor"], record["world"], record["replay"]))

    def test_naming_it_hands_over_the_frame_the_cursor_stands_on(self):
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            _cursor, named = self.walk[index]
            problems += named_run_problems("naming the appearance at frame %d" % target, named)
            self.assertRegex(str((named["cells"] or {}).get("upload_identity")), BATCH_IDENTITY,
                             "the named read at frame %d answered no identity for the batch: %s"
                             % (target, json.dumps(named["cells"])))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.settled["replay"], 0,
                         "a named read with the world already on that frame replayed %r time(s): %s"
                         % (self.settled["replay"], json.dumps(self.settled["delta"])))

    def test_the_same_frame_read_twice_hands_over_the_same_bytes(self):
        seen = {}
        for index, target in enumerate(CURSOR_WALK):
            _cursor, named = self.walk[index]
            batch = (named["cells"] or {}).get(BATCH_CELL)
            seen.setdefault(target, []).append(batch)
        twice = {frame: batches for frame, batches in seen.items() if len(batches) > 1}
        self.assertTrue(twice, "this walk never reached a frame twice (%r), so nothing here was judged"
                               " against the cache: %r" % (CURSOR_WALK, list(seen)))
        problems = []
        for frame, batches in sorted(twice.items()):
            if len(set(batches)) != 1 or not batches[0]:
                problems.append("frame %d was handed over as %r: the same frame is not the same bytes twice"
                                % (frame, batches))
        print("[T107] the frames this walk reached more than once and the bytes each visit handed over: %s"
              % json.dumps({str(frame): batches for frame, batches in sorted(twice.items())}))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertIn(CURSOR_WALK[3], twice,
                      "the walk was supposed to come back to frame %d: %r" % (CURSOR_WALK[3], list(seen)))

    def test_a_cursor_move_out_of_range_is_still_refused(self):
        record = self.out_of_range
        print("[T107] set_frame(%d): error=%r cursor=%r world=%r"
              % (OUT_OF_RANGE_FRAME, record["error"],
                 (self.out_of_range_after.get("state") or {}).get(CURSOR_CELL),
                 (self.out_of_range_after.get("state") or {}).get(WORLD_CELL)))
        self.assertIsNotNone(record["error"], "an out-of-range cursor move was not refused: %s"
                             % fold(json.dumps(record["answer"])))
        said = record["text"]
        named = LIVE_RANGE.search(said)
        self.assertIsNotNone(named, "the refusal does not name the two ends of the range it judged: %s"
                             % fold(json.dumps(record["answer"])))
        low, high = int(named.group("low")), int(named.group("high"))
        self.assertLessEqual(low, min(CURSOR_WALK),
                             "the refusal names a live range that starts after %d, a frame this walk landed on"
                             " (%d): %s" % (min(CURSOR_WALK), low, fold(said)))
        self.assertGreaterEqual(high, max(CURSOR_WALK),
                                "the refusal names a live range that ends before %d, a frame this walk landed"
                                " on (%d): %s" % (max(CURSOR_WALK), high, fold(said)))
        self.assertGreater(OUT_OF_RANGE_FRAME, high,
                           "the refusal names a range holding the frame it refused (%d): %s"
                           % (OUT_OF_RANGE_FRAME, fold(said)))
        self.assertEqual(record["error"], "ContextRefusedError",
                         "the refusal does not come as the refusal class: %s"
                         % fold(json.dumps(record["answer"])))
        before = self.out_of_range_before.get("state") or {}
        after = self.out_of_range_after.get("state") or {}
        self.assertEqual(after.get(CURSOR_CELL), before.get(CURSOR_CELL),
                         "the refused move still moved the cursor: %r -> %r"
                         % (before.get(CURSOR_CELL), after.get(CURSOR_CELL)))
        self.assertEqual(after.get(WORLD_CELL), before.get(WORLD_CELL),
                         "the refused move still moved the world: %r -> %r"
                         % (before.get(WORLD_CELL), after.get(WORLD_CELL)))
        self.assertEqual(self.out_of_range["replay"], 0,
                         "the refused move ran the world: %s" % json.dumps(self.out_of_range["delta"]))

    def test_a_command_that_changed_nothing_leaves_the_replay_phase_alone(self):
        problems = []
        for bracket in self.quiet:
            if bracket["replay"] != 0:
                problems.append("the command %r left the evaluator replaying %r time(s) (%s) - in"
                                " export preview nothing replays unless a request names it"
                                % (bracket["code"], bracket["replay"], json.dumps(bracket["delta"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_delivery_path_still_bakes_the_whole_range_with_its_own_world(self):
        problems = bake_problems("the command line bake", self.bake)
        self.assertEqual(problems, [], "\n".join(problems))
        for product in self.bake.get("outputs") or []:
            self.assertTrue(product.get("bytes") or 0,
                            "the bake wrote an empty product: %s" % json.dumps(product))


if __name__ == "__main__":
    unittest.main(verbosity=2)
