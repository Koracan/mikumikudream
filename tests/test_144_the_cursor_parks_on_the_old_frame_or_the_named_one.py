#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程（**一次**：整串 op 跑在同一台窗口上），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker
#   数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。反证那一族一条窗口都不起。
"""只读的名字（像素投影那一族）跑完之后，会话游标只许停在两处之一 —— 这是一枚**欠账钉子**。

**它判的不是「只读路径不动游标」。** spec 的 Out of Scope 第 5 条明说 `pixel_of` 会挪游标这个
缺陷**这一程不修**（正经修法要另开一份求值，动的是全局共享的那一份 world）。所以这里判的是一条
今天成立、修好之后**仍然**成立的不变式：

    走只读路径之后，会话游标只许停在两处之一 ——
      1. 跑之前的那一帧（「没动」那一支），或者
      2. 答案自己点名的那一帧（[PIXEL-OF] 行里的 frame=，「答案说了算」那一支）。
    停在任何**第三处**就红，并把三个帧号（原帧 / 点名的帧 / 落到的帧）都点名说出来。

今天的事实：落在第 2 支。原因是装载那一刻定下了手柄请求里那一帧，而只读路径去求值它：
`pixel_of -> gizmo_.project_bone_pixel -> ensure_frame -> evaluate_at(request_.frame) -> timeline().go_to`。
修好之后它落在第 1 支，这条判据继续绿 —— 它钉的是「不许停到第三处」，不是「今天必须是哪一种」。

**射程（它不判什么）**：它不判求值出来的数值（世界坐标 / 像素 / 相机矩阵），也不判游标**该不该**
动；它只判游标**落在哪儿**，外加一个前提：那两个合法落点这一次真的不是同一处（否则这条判据空转）。
数值那一半与「只要一台相机」那一半由 test_66_viewport_navigation 那一族判；[STEP] 与 [PIXEL-OF]
两行的形状也从那一份拿，不在这里另抄一份。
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
#   [STEP] / [PIXEL-OF] 两行的形状，与「机器上留着哪几个注入要清掉」，都只写在那一份里
#   （本票的判据读的就是那一族的读数）：这里只借名字，不另立一份形状。
from test_66_viewport_navigation import INJECTIONS, PIXEL_OF, STEP, text_of  # noqa: E402

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
MOTION = "assets/fixtures/single-joint-pendulum.vmd"
BONE = 0
#: 两次只读之前游标各被挪到的那一帧（**输入**，不是从实现里读来的期望值）：两个数都必须与答案点名的
#: 那一帧不同，否则两处合法落点重合，这条判据就空转。
SETUP_FRAME = 5
SECOND_FRAME = 2

#: 会话游标就在这一格里：[STEP] 行 state= 那一格（探针印的会话状态文本，key=value 形）的 frame 那一格。
#: 抓的是**整词** frame=（下划线是词里的一部分，所以 upload_frame= 不会被认成它），而 start= / load_end= 里
#: 根本没有 frame 这个词。
FRAME_CELL = re.compile(r"\bframe=(?P<frame>-?\d+)")

#: 整串 op（下标就是 op 号）：0/1 装载、2 把游标挪走、3 走一次只读路径、4 再挪走、5 再走一次。
OPS = ("open-model:" + MODEL, "open-motion:" + MOTION,
       "frame:%d" % SETUP_FRAME, "pixel-of:%d" % BONE,
       "frame:%d" % SECOND_FRAME, "pixel-of:%d" % BONE)

#: 一次判读要的三格：(设游标的 op, 那一帧, 只读那一族的 op)。两格成对出现是**构造出来的**：
#: 设游标那条 op 与只读那条 op 之间没有别的 op，所以前者的收尾状态就是后者的起点。
READS = ((2, SETUP_FRAME, 3), (4, SECOND_FRAME, 5))

#: 游标落处的三个具名分支。
PARKED_ON_THE_OLD_FRAME = "old-frame"
PARKED_ON_THE_NAMED_FRAME = "named-frame"
PARKED_SOMEWHERE_ELSE = "third-place"
UNREADABLE = "unreadable"

#: 两处**合法**落点。
LEGAL = (PARKED_ON_THE_OLD_FRAME, PARKED_ON_THE_NAMED_FRAME)


def run_probe(*ops, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_probe got extra keyword arguments: %r" % (kwargs,))
    argv = ["window_probe"]
    for op in ops:
        argv += ["--op", op]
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
    """op #index 跑完之后会话的游标（[STEP] 行 state= 那一格里 frame= 那一格）。

    为什么读这一条 op **自己**那一行：探针是在 run_window_op 返回**之后**才印这一行的，所以这一行
    上的状态是「这条 op 跑完之后」，不是「跑之前」。读不到那一格就是一个失败 —— 缺格不许读成
    「游标没动」（那样这一条会在一份截短的读数上绿）。
    """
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
    """op #index 这一条只读路径的答案自己点名的帧（[PIXEL-OF] 行里的 frame=）。"""
    row = _line_map(proc, PIXEL_OF).get(index)
    if row is None:
        raise AssertionError("op #%d has no [PIXEL-OF] line, so no frame was named by the answer:\n%s"
                             % (index, text_of(proc)[-800:]))
    if row["ok"] != "1":
        raise AssertionError("op #%d refused the bone pixel, so the answer named no frame and this criterion"
                             " has nothing to judge (a refusal is not a green):\n%s" % (index, row["raw"]))
    return int(row["frame"])


def cursor_verdict(before, named, after):
    """三个帧号 -> (落处那一支的名字, 一句话)。**唯一**一份判法：窗口那一跑与反证喂的是同一个函数。"""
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
    """一串 (标签, before, named, after) -> 问题清单。**空表是一条问题**：那样什么都没判。"""
    if not readings:
        return ["nothing was judged: this run carried no (before / named / after) triple at all - an empty"
                " set is RED, it is not 'the cursor stayed put everywhere'"]
    problems = []
    for label, before, named, after in readings:
        branch, why = cursor_verdict(before, named, after)
        if branch not in LEGAL:
            problems.append("%s: %s" % (label, why))
    return problems


class TheJudgementTest(unittest.TestCase):
    """判法本身（反证：同一个判定函数喂坏输入必须红）。这一族一条窗口都不起。"""

    def test_the_old_frame_is_one_of_the_two_places(self):
        branch, why = cursor_verdict(5, 0, 5)
        self.assertEqual(branch, PARKED_ON_THE_OLD_FRAME, why)
        self.assertIn("frame 5", why, why)

    def test_the_named_frame_is_the_other_place(self):
        branch, why = cursor_verdict(5, 0, 0)
        self.assertEqual(branch, PARKED_ON_THE_NAMED_FRAME, why)
        self.assertIn("frame 0", why, why)

    def test_a_third_place_is_red_and_names_all_three_frames(self):
        """反证：答案说 0、游标落在 7、而它原来在 5 —— 7 既不是 0 也不是 5，必须红，且三个都点名。"""
        branch, why = cursor_verdict(5, 0, 7)
        self.assertEqual(branch, PARKED_SOMEWHERE_ELSE, why)
        for frame in ("frame 7", "frame 5", "frame 0"):
            self.assertIn(frame, why,
                          "a red has to name all three frames (where it landed / where it was / what the"
                          " answer named); this one does not say %r: %s" % (frame, why))
        self.assertEqual(cursor_problems([("op 3 (pixel-of:0)", 5, 0, 7)]),
                         ["op 3 (pixel-of:0): " + why],
                         "the same bad input has to come out of the set-level judgement too")

    def test_a_cell_that_was_not_read_is_red_not_green(self):
        for readings in ((None, 0, 0), (5, None, 5), (5, 0, None), (5, 0, "5")):
            with self.subTest(readings=readings):
                branch, why = cursor_verdict(*readings)
                self.assertEqual(branch, UNREADABLE,
                                 "a cell that was not read was taken for a green: %r -> %s"
                                 % (readings, why))
                self.assertEqual(len(cursor_problems([("op 3 (pixel-of:0)",) + readings])), 1)

    def test_a_run_that_carried_no_reading_at_all_is_red(self):
        problems = cursor_problems([])
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("nothing was judged", problems[0])
        self.assertEqual(cursor_problems([("op 3 (pixel-of:0)", 5, 0, 0)]), [])


class _FakeProbe(object):
    """一份**假**的探针读数：只为了让读那两格的函数被喂坏输入，一条窗口都不起。"""

    def __init__(self, text):
        self.stdout = text
        self.stderr = ""
        self.returncode = 0


#: 一行**真形状**的 [STEP]（整行照探针的印法写）：上传格 / 起止格都带帧号，只有 state 那一格里的
#: frame= 才是会话游标。这两行是下面那几条反证的输入。
FAKE_STEP = (
    "[STEP] window op 3 pixel-of:0 ok=1 status=ok action=pixel_of command=pixel_of account_delta=0"
    " account_lines=1 record_delta=1 record_lines=1 upload=frame:99 viewport=frame:99"
    " upload_vertices=1 upload_indices=1 upload_frame=99"
    " state=has_session=1 frame=5 start=0 end=40 load_end=40 upload_error=- message=nothing\n")
FAKE_PIXEL_OF = (
    "[PIXEL-OF] window op 3 ok=1 bone=0 name='x' frame=7 size=1x1 world=(0,0,0) pixel=(0,0)"
    " look_at=(0,0,0) look_at_pixel=(0,0) camera=- view=[] projection=[] error=-\n")


class TheReadingTest(unittest.TestCase):
    """读那两格的函数（反证：喂错行、缺格、被拒的答案，都必须红，不许读成 0 或读成绿）。"""

    def test_the_cursor_comes_from_the_state_cell_and_not_from_a_neighbouring_cell(self):
        #   同一行上还有 upload=frame:99 / viewport=frame:99 / upload_frame=99 三个帧号：只认 state 那一格
        #   里的 frame=5。读错格子的话，窗口那一跑会**永远**停在「没动」那一支（绿得毫无意义）。
        proc = _FakeProbe(FAKE_STEP + FAKE_PIXEL_OF)
        self.assertEqual(cursor_after(proc, 3), 5, "the cursor was not read off the state cell")
        self.assertEqual(named_frame(proc, 3), 7, "the frame the answer named was not read off [PIXEL-OF]")

    def test_a_missing_line_or_cell_is_red_and_never_a_zero(self):
        for text in (FAKE_PIXEL_OF, FAKE_STEP.replace(" frame=5", "")):
            with self.subTest(read="the cursor", text=text):
                with self.assertRaises(AssertionError):
                    cursor_after(_FakeProbe(text), 3)
        for text in (FAKE_STEP, FAKE_STEP + FAKE_PIXEL_OF.replace("ok=1", "ok=0")):
            with self.subTest(read="the named frame", text=text):
                with self.assertRaises(AssertionError):
                    named_frame(_FakeProbe(text), 3)


class TheCursorParksOnOneOfTwoFramesTest(unittest.TestCase):
    """真正的那一跑：一串 op 打在同一台窗口上，三格读数都从这一跑里来。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(*OPS)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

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
        #   前提按构造开出来（不赌时间差、不赌缺省值）：游标被挪到 SETUP_FRAME / SECOND_FRAME，而答案
        #   点名的是装载那一刻定下的那一帧。两个数不同，这条判据才不是空转。
        for read in self.readings():
            self.assertEqual(read["before"], read["expected_before"],
                             "%s: the cursor was not on the frame this run asked for before the read, so this"
                             " read is not the one this criterion set up" % read["label"])
            self.assertNotEqual(read["before"], read["named"],
                                "%s: the frame the answer named is the frame the cursor was already on, so"
                                " the two legal places are one place and this criterion would run vacuously"
                                % read["label"])

    def test_a_third_landing_place_would_be_red_on_this_runs_own_numbers(self):
        #   反证走**这一跑自己的**两个帧号：把落点那一格换成第三个帧（比原帧与点名的帧都大 1，两处都不是），
        #   同一个判定函数必须红，并把三个帧号都点名。「这条判据会不会红」必须在**真的那两个数**上问
        #   一次：只在一组编出来的数上问，答的是那个函数的性质，不是这条判据接上产品之后的性质。
        for read in self.readings():
            third = max(read["before"], read["named"]) + 1
            problems = cursor_problems([(read["label"], read["before"], read["named"], third)])
            self.assertEqual(len(problems), 1,
                             "%s: a landing place of %d (neither %d nor %d) was taken for a green: %r"
                             % (read["label"], third, read["before"], read["named"], problems))
            for frame in (third, read["before"], read["named"]):
                self.assertIn("frame %d" % frame, problems[0],
                              "%s: the red does not name frame %d: %s"
                              % (read["label"], frame, problems[0]))

    def test_the_cursor_parks_on_the_old_frame_or_the_one_the_answer_named(self):
        readings = self.readings()
        self.assertEqual(len(readings), len(READS), readings)
        problems = cursor_problems([(read["label"], read["before"], read["named"], read["after"])
                                    for read in readings])
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
