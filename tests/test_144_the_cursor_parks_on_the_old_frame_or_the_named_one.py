#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""削过（票 20）：11 条里删了 9 条。①五条判的是 cursor_verdict 这个判定函数自己的分支（"它把 5 / 0 / 7 分成
三种、红里点三个帧号"）——那是判据自己的形状，产品怎么改都不影响它们，它们红的时候也说不出产品坏在哪 ②两条拿
一行手写的 [STEP] 文本喂 [STEP] 的解析器 ③一条只判探针退出码 ④一条拿本次读数里另造一个落点喂判定函数。留下的
两条：读数里两个合法落点真的是两个地方（否则空转），以及游标真的落在其中一处。要红只需让产品把游标停在第三处
（见票 20 的注入表）。若哪天产品把「这一帧落在哪儿」写成答案里的一格，判定函数那五条可以按那一格重新立。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_13_gui_shell import gui_environment  # noqa: E402
from test_66_viewport_navigation import INJECTIONS, PIXEL_OF, text_of  # noqa: E402

import hashing  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t144-the-cursor-parks")

#   标签那一格（op 与 ok 之间）在脚本那条输入下是"算子名 + 参数"，可以带空格，所以读到 " ok=" 为止。
#   这一条不住在 test_66 里：那一份按单 token 标签读，而它的读者是那一族自己的方言串（改它不在本票里）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) account_delta=(?P<account_delta>-?[0-9]+) "
    r"account_lines=(?P<account_lines>[0-9]+) record_delta=(?P<record_delta>-?[0-9]+) "
    r"record_lines=(?P<record_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"
BONE = 0
# 两个挪到的帧必须与答案点名的那一帧不同，否则两处合法落点重合、判据空转
SETUP_FRAME = 5
SECOND_FRAME = 2

# 抓整词 frame=：upload_frame= 不算（下划线是词的一部分）
FRAME_CELL = re.compile(r"\bframe=(?P<frame>-?\d+)")

#   探针这一次跑的脚本：一行 = 一次算子调用（票 07：--script 只收文件）。旁边那一列是同一个调用在
#   判据消息里的短名字 —— 说的是同一次调用，不读产品的任何一格。
STEPS = (("open_model", "mmdm.invoke_operator('open_model', path=%r)" % MODEL),
         ("open_motion", "mmdm.invoke_operator('open_motion', path=%r)" % MOTION),
         ("set_frame %d" % SETUP_FRAME, "mmdm.invoke_operator('set_frame', frame=%d)" % SETUP_FRAME),
         ("pixel_of %d" % BONE, "mmdm.invoke_operator('pixel_of', bone=%d)" % BONE),
         ("set_frame %d" % SECOND_FRAME, "mmdm.invoke_operator('set_frame', frame=%d)" % SECOND_FRAME),
         ("pixel_of %d" % BONE, "mmdm.invoke_operator('pixel_of', bone=%d)" % BONE))
OPS = tuple(label for label, _line in STEPS)

# 设游标那条 op 与只读那条 op 之间没有别的 op，所以前者的收尾状态就是后者的起点
READS = ((2, SETUP_FRAME, 3), (4, SECOND_FRAME, 5))

PARKED_ON_THE_OLD_FRAME = "old-frame"
PARKED_ON_THE_NAMED_FRAME = "named-frame"
PARKED_SOMEWHERE_ELSE = "third-place"
UNREADABLE = "unreadable"

LEGAL = (PARKED_ON_THE_OLD_FRAME, PARKED_ON_THE_NAMED_FRAME)


def probe_script(lines):
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    if not os.path.isfile(path):
        scratch = path + ".%d.part" % os.getpid()
        with open(scratch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(scratch, path)
    return path


def run_probe(**kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_probe got extra keyword arguments: %r" % (kwargs,))
    argv = ["python", "--script", probe_script([line for _label, line in STEPS])]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def cursor_after(proc, index):
    row = _line_map(proc, STEP).get(index)
    if row is None:
        raise AssertionError("the probe printed no [STEP] line for op #%d, so the cursor after it was never"
                             " read:\n%s" % (index, text_of(proc)[-800:]))
    match = FRAME_CELL.search(row["state"])
    if match is None:
        raise AssertionError("the state cell of op #%d carries no frame at all (a cell that was not read is"
                             " RED, it is not 'the cursor stayed put'):\n%s" % (index, row["raw"]))
    return int(match.group("frame"))


def named_frame(proc, index):
    row = _line_map(proc, PIXEL_OF).get(index)
    if row is None:
        raise AssertionError("op #%d has no [PIXEL-OF] line, so no frame was named by the answer:\n%s"
                             % (index, text_of(proc)[-800:]))
    if row["ok"] != "1":
        raise AssertionError("op #%d refused the bone pixel, so the answer named no frame and this criterion"
                             " has nothing to judge (a refusal is not a green):\n%s" % (index, row["raw"]))
    return int(row["frame"])


def cursor_verdict(before, named, after):
    for label, value in (("before", before), ("named", named), ("after", after)):
        if isinstance(value, bool) or not isinstance(value, int):
            return UNREADABLE, ("the %s frame of this read is not a frame number (%r) - a cell that was not"
                                " read is RED, it is not 'the cursor stayed put'" % (label, value))
    if after == before:
        return PARKED_ON_THE_OLD_FRAME, (
            "the cursor came to rest at frame %d - the frame it was already on before this read"
            " (the answer named frame %d)" % (after, named))
    if after == named:
        return PARKED_ON_THE_NAMED_FRAME, (
            "the cursor came to rest at frame %d - the frame the answer itself named (it was on frame %d"
            " before the read)" % (after, before))
    return PARKED_SOMEWHERE_ELSE, (
        "the cursor came to rest at frame %d, which is neither the frame it was on before this read"
        " (frame %d) nor the frame the answer named (frame %d)" % (after, before, named))


def cursor_problems(readings):
    if not readings:
        return ["nothing was judged: this run carried no (before / named / after) triple at all - an empty"
                " set is RED, it is not 'the cursor stayed put everywhere'"]
    problems = []
    for label, before, named, after in readings:
        branch, why = cursor_verdict(before, named, after)
        if branch not in LEGAL:
            problems.append("%s: %s" % (label, why))
    return problems


class TheCursorParksOnOneOfTwoFramesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe()
        cls.blob = text_of(cls.proc)
        assert cls.proc.returncode == 0, cls.blob

    def readings(self):
        out = []
        for setter, expected_before, read_only in READS:
            out.append({
                "label": "op %d (%s) -> op %d (%s)" % (setter, OPS[setter], read_only, OPS[read_only]),
                "expected_before": expected_before,
                "before": cursor_after(self.proc, setter),
                "named": named_frame(self.proc, read_only),
                "after": cursor_after(self.proc, read_only),
            })
        return out

    def test_the_two_legal_places_really_are_two_places_this_time(self):
        for read in self.readings():
            self.assertEqual(read["before"], read["expected_before"],
                             "%s: the cursor was not on the frame this run asked for before the read, so this"
                             " read is not the one this criterion set up" % read["label"])
            self.assertNotEqual(read["before"], read["named"],
                                "%s: the frame the answer named is the frame the cursor was already on, so"
                                " the two legal places are one place and this criterion would run vacuously"
                                % read["label"])

    def test_the_cursor_parks_on_the_old_frame_or_the_one_the_answer_named(self):
        readings = self.readings()
        self.assertEqual(len(readings), len(READS), readings)
        problems = cursor_problems([(read["label"], read["before"], read["named"], read["after"])
                                    for read in readings])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
