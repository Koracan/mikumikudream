#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14：批身份与帧身份各有一个名字，不再共用同一个名字。

两条身份串都是产品自报的读数（本模块不起窗口）：
* 批身份 = appearance 算子的 upload_identity（无窗口宿主的控制端口上读），它答"第几份不同的姿态"，名字是 pose；
* 帧身份 = timeline_dump 写出来的 frame_identity（命令行算子，它自己开一份会话），它答"第几次打开"，名字是 open。

改之前两条都叫 sequence（同一名字、两个源），所以前三条用例在改之前红。反证那一条把两个值互换（批身份拿
open 的值、帧身份拿 pose 的值）：两半判据都必红 —— 判的是"哪一个值答哪一个源"，不是"名字对不对"。

判不了什么：
- "同一份姿态跨一次打开又答同一个号"：批身份那一格是这一份会话的姿态发布序号（姿态逐位不变就不涨；变过再回到
  同一帧又是另一个号）。导入一份动作今天落在当前模型那一份上、会话不重开，姿态于是又发布一次；甚至不重开、只
  换帧再回来也拿新号（另一次手驱的读数：frame 0 的 pose:1 → 换到 frame 9 再回 frame 0 是 pose:11）。这一条只判
  "一次打开没有把姿态号变成打开的次数、两条身份各带自己的名字、读一次不是一次姿态写"。
- "open: 跨打开会长一号"：帧身份来自 timeline_dump 自己开的那一份会话，每一次打开都是它的第一次，所以任何一跑
  里它都是 1；跨会话的大小在本产品上量不出来。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402
import tmp_root                                            # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t271-two-names")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"
# 两个名字：批身份说"第几份不同的姿态"，帧身份说"第几次打开"
POSE = "pose"
OPEN = "open"
# 今天两个身份共用的那个名字（这一票要收掉的就是它）
SHARED = "sequence"
WHOLE = re.compile(r"^-?\d+$")
# 这一趟走的帧：换帧就是另一份姿态
FRAMES = (0, 1, 5, 9)
# 装载注入会把这一趟的读数造坏：判据不接它们
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def identity_cells(text):
    """身份串里的具名格：名字到值（"名字:值" 用 / 连起来；不认识的段跳过）。"""
    cells = {}
    for piece in str(text or "").split("/"):
        name, colon, value = piece.partition(":")
        if colon and name:
            cells[name] = value
    return cells


def with_value(identity, name, value):
    """同一条身份串，把某一个名字的值换掉（反证那一半用它把两个值互换）。"""
    pieces = []
    for piece in str(identity or "").split("/"):
        key, colon, _old = piece.partition(":")
        pieces.append(key + ":" + str(value) if colon and key == name else piece)
    return "/".join(pieces)


def named_problems(identity, name, what):
    """这一条身份串是不是那个名字的身份：名字在、值是整数、共用那个名字不再出现。"""
    problems = []
    if not str(identity or "").strip():
        return ["%s: there is no identity string at all (%r)" % (what, identity)]
    cells = identity_cells(identity)
    if SHARED in cells:
        problems.append("%s: the identity still carries %r as a name (%r) -- one name for two counters, so a"
                        " reader cannot tell 'which distinct pose' from 'how many times this session opened'"
                        % (what, SHARED + ":", identity))
    if name not in cells:
        problems.append("%s: the identity carries no %r name (%r), and that is the name this counter has to"
                        " say: %r" % (what, name + ":", identity, name))
    elif WHOLE.match(cells[name]) is None:
        problems.append("%s: the %r name reads %r, and that is not a whole number (%r)"
                        % (what, name + ":", cells[name], identity))
    for other in (POSE, OPEN):
        if other != name and other in cells:
            problems.append("%s: the identity names %r as well (%r): one counter, one name"
                            % (what, other + ":", identity))
    return problems


def pose_series_problems(series):
    """series: [{"pose": 哪一份姿态, "identity": 批身份}]，全部取自同一份会话。

    批身份答"第几份不同的姿态"：同一份姿态（中间没有东西动过）两次读必须同一个值，姿态变了必须另一个值。
    """
    problems = []
    for entry in series:
        problems += named_problems(entry["identity"], POSE, "the batch identity of %s" % entry["pose"])
    values = {}
    for entry in series:
        cells = identity_cells(entry["identity"])
        if POSE in cells:
            values.setdefault(entry["pose"], []).append(cells[POSE])
    for pose in sorted(values):
        seen = values[pose]
        if len(set(seen)) > 1:
            problems.append("%s: the same pose answered %d different numbers (%r): the batch identity is"
                            " moving inside one pose, so it does not answer 'which distinct pose'"
                            % (pose, len(set(seen)), seen))
    by_value = {}
    for pose in sorted(values):
        if len(set(values[pose])) != 1:
            continue
        value = values[pose][0]
        if value in by_value:
            problems.append("%s and %s carry the same %r number %r, yet they are two different poses: the"
                            " batch identity does not answer 'which distinct pose'"
                            % (by_value[value], pose, POSE + ":", value))
        else:
            by_value[value] = pose
    return problems


def open_run_problems(run):
    """run: [{"frame": n, "identity": 帧身份}]，全部取自同一次打开的那一份会话（一次 timeline_dump）。

    帧身份答"第几次打开"：一份会话里它不随帧动 —— 一次打开一个值，这一趟的每一帧都报那一个值。
    """
    problems = []
    values = {}
    for entry in run:
        problems += named_problems(entry["identity"], OPEN, "the frame identity at frame %d" % entry["frame"])
        cells = identity_cells(entry["identity"])
        if OPEN in cells:
            values.setdefault(cells[OPEN], []).append(entry["frame"])
    if len(values) > 1:
        problems.append("one opened session answers %d different open numbers (%s): the frame identity moves"
                        " with the frame, so it does not answer 'how many times this session opened'"
                        % (len(values), json.dumps({name: frames for name, frames in values.items()},
                                                   sort_keys=True)))
    return problems


def timeline_dump(name, scrub):
    """命令行算子 timeline_dump 写出来的那一份 JSON：里面每一格请求带一条帧身份。"""
    output = os.path.join(TMP, name + ".json")
    if os.path.isfile(output):
        os.remove(output)
    env = dict(os.environ)
    for injection in INJECTIONS:
        env.pop(injection, None)
    argv = [MMDM, "timeline_dump", "--output", output, "--model", MODEL, "--motion", MOTION,
            "--scrub", scrub]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env)
    data = None
    if os.path.isfile(output):
        with open(output, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def run_of(data):
    """那一趟的帧身份：按产品印出来的顺序，每一格请求一条。"""
    return [{"frame": request["frame"], "identity": request["frame_identity"]}
            for request in data["requests"]]


class TheTwoIdentitiesHaveTwoNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = PortOnAHostWithNoWindow("t271-two-names")
        cls.opening = [(operator, cls.operator(operator, **params))
                       for operator, params in door(MODEL, MOTION)]
        for label, answer in cls.opening:
            if not answer.get("ok"):
                raise AssertionError("%s did not run on the host with no window: %s"
                                     % (label, fold(json.dumps(answer))))

        # 第一份会话：第一帧读两次（中间什么都不动 = 同一份姿态），然后换帧（另一份姿态）
        cls.batch = [dict(cls.read_the_batch(FRAMES[0]), pose="frame %d" % FRAMES[0])]
        cls.batch.append(dict(cls.read_the_batch(FRAMES[0], move=False), pose="frame %d" % FRAMES[0]))
        for frame in FRAMES[1:]:
            cls.batch.append(dict(cls.read_the_batch(frame), pose="frame %d" % frame))

        # 重新打开一次：同一条 motion 再装载一次，落在当前模型那一份上（会话不重开，游标留在原处）。
        #   随后两次读之间什么都不动：姿态那一格在这两次读之间必须一个字都不动。
        cls.reopening = cls.operator("open_motion", path=MOTION)
        if not cls.reopening.get("ok"):
            raise AssertionError("open_motion did not run on the host with no window: %s"
                                 % (fold(json.dumps(cls.reopening)),))
        cls.reopened = cls.read_the_batch(FRAMES[-1], move=False)
        cls.reopened_again = cls.read_the_batch(FRAMES[-1], move=False)
        for entry in (cls.reopened, cls.reopened_again):
            #   读的是产品自己报的那一帧，不是判据以为的那一帧：这一跑站在哪，读数那一格说。
            entry["pose"] = "frame %s after the reopen" % identity_cells(entry["identity"]).get("frame")

        # 帧身份那一侧：一次打开一份会话，这一趟走同样的那几帧
        cls.dump_proc, cls.dump = timeline_dump("first", ",".join(str(frame) for frame in FRAMES))
        if cls.dump_proc.returncode != 0 or cls.dump is None:
            raise AssertionError("timeline_dump did not run (rc=%d): %s"
                                 % (cls.dump_proc.returncode, fold(cls.dump_proc.stdout + cls.dump_proc.stderr)))
        cls.first_run = run_of(cls.dump)
        # 再打开一次：又一次打开写出来的是另一份会话
        cls.again_proc, cls.again = timeline_dump("again", "0")
        if cls.again_proc.returncode != 0 or cls.again is None:
            raise AssertionError("the second timeline_dump did not run (rc=%d): %s"
                                 % (cls.again_proc.returncode, fold(cls.again_proc.stdout + cls.again_proc.stderr)))
        cls.second_run = run_of(cls.again)

        for entry in cls.batch + [cls.reopened, cls.reopened_again]:
            print("[T271] batch identity, %-34s: %s" % (entry["pose"], entry["identity"]))
        for entry in cls.first_run + cls.second_run:
            print("[T271] frame identity, frame %d: %s" % (entry["frame"], entry["identity"]))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def operator(cls, name, **params):
        return run_operator(cls.port, name, params)

    @classmethod
    def read_the_batch(cls, frame, move=True):
        """在无窗口宿主上站到那一帧（move=False 就是不站过去，直接再读一次），读这批字节的身份。"""
        if move:
            answer = cls.operator("set_frame", frame=frame)
            if not answer.get("ok"):
                raise AssertionError("set_frame(%d) did not run: %s" % (frame, fold(json.dumps(answer))))
        answer = cls.operator("appearance")
        identity = str((answer.get("data") or {}).get("upload_identity") or "")
        if not answer.get("ok") or not identity:
            raise AssertionError("the appearance reading at frame %d carries no upload identity: %s"
                                 % (frame, fold(json.dumps(answer))))
        return {"frame": frame, "identity": identity}

    def test_the_batch_identity_says_which_pose(self):
        problems = pose_series_problems(self.batch)
        self.assertEqual(problems, [], "\n".join(problems))
        values = {entry["pose"]: identity_cells(entry["identity"]).get(POSE) for entry in self.batch}
        print("[T271] the batch identity under the name %r: %s" % (POSE + ":", json.dumps(values, sort_keys=True)))

    def test_the_frame_identity_says_which_open(self):
        problems = open_run_problems(self.first_run)
        self.assertEqual(problems, [], "\n".join(problems))
        values = [identity_cells(entry["identity"]).get(OPEN) for entry in self.first_run]
        print("[T271] the frame identity under the name %r over the frames %s of one opened session: %s"
              % (OPEN + ":", [entry["frame"] for entry in self.first_run], values))

    def test_the_two_names_do_not_interfere(self):
        """同一跑里两条身份各说各的：姿态动了的那一处动的是 pose:，帧动了的那一处 open: 不动；
        重新打开一次之后，姿态那一格仍是它自己的序号（读一次不是一次姿态写：两次读之间什么都不动就一个字不动），
        帧身份那一侧仍是它自己的名字。"""
        problems = []
        for entry in self.batch:
            problems += named_problems(entry["identity"], POSE, "the batch identity of %s" % entry["pose"])
        for entry in self.first_run:
            problems += named_problems(entry["identity"], OPEN, "the frame identity at frame %d" % entry["frame"])
        first = identity_cells(self.batch[0]["identity"]).get(POSE)
        moved = identity_cells(self.batch[2]["identity"]).get(POSE)
        if first is not None and first == moved:
            problems.append("the pose moved from frame 0 to frame 5 and the batch identity answered the same"
                            " number (%r): the pose counter is not answering the pose" % (first,))
        opens = {identity_cells(entry["identity"]).get(OPEN) for entry in self.first_run}
        if len(opens) != 1:
            problems.append("the frame moved inside one opened session and the frame identity moved with it:"
                            " %s" % json.dumps([entry["identity"] for entry in self.first_run]))
        self.assertEqual(problems, [], "\n".join(problems))

        # 重新打开一次之后：姿态那一格在这一份会话里仍是"第几份姿态"的号。两次读之间什么都没动，号必须一个字
        # 都不动（读一次不是一次姿态写）；两条身份也仍各带自己的名字。
        reopened = identity_cells(self.reopened["identity"]).get(POSE)
        reopened_again = identity_cells(self.reopened_again["identity"]).get(POSE)
        after = []
        for entry in (self.reopened, self.reopened_again):
            after += named_problems(entry["identity"], POSE, "the batch identity of %s" % entry["pose"])
        for entry in self.second_run:
            after += named_problems(entry["identity"], OPEN, "the frame identity at frame %d" % entry["frame"])
        print("[T271] after one reopen, %s: pose %r then %r with nothing in between; before the reopen frame %s"
              " answered %r; the frame identity of the second opened session: %s"
              % (self.reopened["pose"], reopened, reopened_again, FRAMES[0], first, self.second_run[0]["identity"]))
        self.assertEqual(after, [], "\n".join(after))
        self.assertEqual(reopened, reopened_again,
                         "two readings with nothing in between answered two different pose numbers (%r -> %r):"
                         " reading the appearance is being counted as a pose write, so that number does not"
                         " answer 'which pose'" % (reopened, reopened_again))

    def test_swapping_the_two_values_makes_the_judge_go_red(self):
        """反证：把两个值互换（批身份拿 open 的值、帧身份拿 pose 的值），两半判据都必红。"""
        opens = {entry["frame"]: identity_cells(entry["identity"]).get(OPEN) for entry in self.first_run}
        poses = {}
        for entry in self.batch:
            poses.setdefault(entry["pose"], identity_cells(entry["identity"]).get(POSE))
        self.assertTrue(all(value is not None for value in opens.values()),
                        "this arm has no open value to swap with: %r" % (opens,))
        self.assertTrue(all(value is not None for value in poses.values()),
                        "this arm has no pose value to swap with: %r" % (poses,))

        forged_batch = [{"pose": entry["pose"],
                         "identity": with_value(entry["identity"], POSE, opens.get(entry["frame"], "?"))}
                        for entry in self.batch]
        forged_run = [{"frame": entry["frame"],
                       "identity": with_value(entry["identity"], OPEN,
                                              poses.get("frame %d" % entry["frame"], "?"))}
                      for entry in self.first_run]
        pose_problems = pose_series_problems(forged_batch)
        open_problems = open_run_problems(forged_run)
        print("[T271] the swap, batch side: %s" % json.dumps([entry["identity"] for entry in forged_batch]))
        print("[T271] the swap, frame side: %s" % json.dumps([entry["identity"] for entry in forged_run]))
        print("[T271] the swapped batch identity is red on %d count(s):\n%s"
              % (len(pose_problems), "\n".join(pose_problems)))
        print("[T271] the swapped frame identity is red on %d count(s):\n%s"
              % (len(open_problems), "\n".join(open_problems)))
        self.assertTrue(pose_problems,
                        "the batch identity was handed the open counter's value and the judge stayed green: it"
                        " is judging the name, not which value answers which source (%s)"
                        % json.dumps([entry["identity"] for entry in forged_batch]))
        self.assertTrue(open_problems,
                        "the frame identity was handed the pose counter's value and the judge stayed green: it"
                        " is judging the name, not which value answers which source (%s)"
                        % json.dumps([entry["identity"] for entry in forged_run]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
