#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""帧缓存与画面读的键跟着视图走，而游标不在那把键里：来回擦帧仍然是命中。

判的只有产品自报的读数（一支器械驱动会话自己的游标并在每一步报一行，行形在 tests/instrument_self_report.py）：
每一步的视图身份、视图那把帧键、画面键，以及这一帧答不答得了与命中、失准、失效三个计数。不读源码文本，不取钟。

判什么
------
一、游标不在帧键里：同一份视图、只把游标从一帧挪到相邻那一帧，两行的 frame_key 相等，而它们的 view 不等。
二、来回擦帧仍然是命中：擦出去再擦回来那一行 cache=hit，命中计数比第一次站上这一帧时多，失效计数还是 0。
三、选择是视图的一格，而不是这一帧字节的一格：在同一帧上换一次选择之后 frame_key 不变、view 变了、picture 变了，
   而这一帧照旧答得出来；再擦一圈回来还是命中，失效计数一次也没涨。
四、候选姿态让这一帧的字节不再是帧号的函数：握着候选时 cache=off、frame_key 变过；丢掉之后 frame_key 回到握着之前
   那一个值，这一帧又答得出来。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二、三只判"两把键相不相等、这一帧答不答得了"，不判键用什么哈希、键里放了哪几格；只要游标与选择进不了帧键，
   换一种同样正确的投影照样绿。四只判"候选在不在手里"，不判它是怎么放进求值那一路的。

判不了什么
----------
- 不判命中花了几毫秒、也不判命中时世界走了几步：那是 bench 的读数，这一条一格钟都没有。
- 不判画面那一份字节：画面键变不变是这里判的，"变了之后画出来的那张对不对"由装配那几条判据判。
- 不判值本身：视图身份、帧键、画面键是产品自己算出来的，这一条只判它们之间的关系。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "frame_keys_follow_the_view_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is frame_keys_follow_the_view_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
FIXTURE = "single-leg-ik"
FRAME = 0

AT_A = "scrub/at-a"
AT_B = "scrub/at-b"
BACK_AT_A = "scrub/back-at-a"
SELECTION = "selection/at-a"
AT_B_AGAIN = "scrub/at-b-again"
BACK_AFTER_SELECTION = "scrub/back-at-a-after-the-selection"
CANDIDATE = "candidate/at-a"
DROPPED = "candidate/dropped"
STEPS = (AT_A, AT_B, BACK_AT_A, SELECTION, AT_B_AGAIN, BACK_AFTER_SELECTION, CANDIDATE, DROPPED)


def run_the_instrument():
    model = os.path.join(FIXTURES, "%s.pmx" % FIXTURE)
    motion = os.path.join(FIXTURES, "%s.vmd" % FIXTURE)
    return instrument.read(UNIT, cwd=ROOT, args=("--model", model, "--motion", motion, "--frame", str(FRAME)),
                           hint=UNIT_HINT)


def rows_by_name(reading):
    rows = {}
    for row in reading.views():
        rows[row["name"]] = row
    return rows


def missing_steps(rows):
    problems = []
    for name in STEPS:
        if name not in rows:
            problems.append("the instrument did not report the step %r (it reported %s)"
                            % (name, sorted(rows)))
    return problems


def every_step_landed(reading):
    if reading.returncode != 0:
        return ["the instrument left with %d: %s" % (reading.returncode, reading.stderr.strip())]
    return []


def cursor_is_not_in_the_key(rows):
    """一：同一份视图里只挪游标，帧键与视图身份各走各的。"""
    problems = []
    if rows[AT_A]["frame_key"] != rows[AT_B]["frame_key"]:
        problems.append("moving the cursor from one frame to the next moved the frame key (%s -> %s): the frame"
                        " number is already the key, so the cursor must not be a cell of it"
                        % (rows[AT_A]["frame_key"], rows[AT_B]["frame_key"]))
    if rows[AT_A]["view"] == rows[AT_B]["view"]:
        problems.append("the view identity stayed %r while the cursor moved to another frame: the cursor is a cell"
                        " of the view" % (rows[AT_A]["view"],))
    return problems


def scrubbing_back_is_a_hit(rows):
    """二：擦回来那一步是命中，失效一次也没涨。"""
    problems = []
    if rows[BACK_AT_A]["cache"] != "hit":
        problems.append("scrubbing back to a frame the cache already answered (%s) read cache=%r: the answer that"
                        " frame had was not used again" % (BACK_AT_A, rows[BACK_AT_A]["cache"]))
    if rows[BACK_AT_A]["hits"] <= rows[AT_A]["hits"]:
        problems.append("the hit count did not move when the scrub came back to a frame it had already answered"
                        " (%d -> %d)" % (rows[AT_A]["hits"], rows[BACK_AT_A]["hits"]))
    if rows[BACK_AT_A]["invalidations"] != 0:
        problems.append("scrubbing away and back invalidated %d model answer(s): a frame's answer was thrown away"
                        " only because the cursor stood somewhere else in between"
                        % rows[BACK_AT_A]["invalidations"])
    return problems


def the_selection_is_not_in_the_frame_key(rows):
    """三：换选择换的是视图与画面，不是这一帧的字节。"""
    problems = []
    if rows[SELECTION]["view"] == rows[AT_A]["view"]:
        problems.append("changing the selection left the view identity at %r: the selection did not reach the view"
                        % (rows[SELECTION]["view"],))
    if rows[SELECTION]["frame_key"] != rows[AT_A]["frame_key"]:
        problems.append("changing the selection moved the frame key (%s -> %s): a selection does not change what"
                        " the frame evaluates to" % (rows[AT_A]["frame_key"], rows[SELECTION]["frame_key"]))
    if rows[SELECTION]["picture"] == rows[AT_A]["picture"]:
        problems.append("changing the selection left the picture key at %r: the picture draws the selection"
                        % (rows[SELECTION]["picture"],))
    if rows[SELECTION]["cache"] != "hit":
        problems.append("a selection change made the frame answer unavailable (cache=%r at %s): the frame's bytes"
                        " did not change" % (rows[SELECTION]["cache"], SELECTION))
    if rows[BACK_AFTER_SELECTION]["cache"] != "hit":
        problems.append("after the selection moved, scrubbing away and back read cache=%r at %s: the answer the"
                        " frame had was not used again" % (rows[BACK_AFTER_SELECTION]["cache"], BACK_AFTER_SELECTION))
    if rows[BACK_AFTER_SELECTION]["invalidations"] != 0:
        problems.append("after the selection moved, scrubbing invalidated %d model answer(s)"
                        % rows[BACK_AFTER_SELECTION]["invalidations"])
    if rows[BACK_AFTER_SELECTION]["frame_key"] != rows[SELECTION]["frame_key"]:
        problems.append("the frame key of a frame changed between two visits whose view differed only in the cursor"
                        " (%s -> %s)" % (rows[SELECTION]["frame_key"], rows[BACK_AFTER_SELECTION]["frame_key"]))
    return problems


def a_candidate_is_not_a_frame_number(rows):
    """四：候选在手里时这一帧的字节不是帧号的函数，丢掉之后那把键回到原处。"""
    problems = []
    if rows[CANDIDATE]["cache"] != "off":
        problems.append("a held candidate pose let the frame cache take part (cache=%r at %s): while a candidate is"
                        " in hand this frame's bytes are not a function of its number, so the cache neither answers"
                        " it nor remembers it" % (rows[CANDIDATE]["cache"], CANDIDATE))
    if rows[CANDIDATE]["frame_key"] == rows[BACK_AFTER_SELECTION]["frame_key"]:
        problems.append("holding a candidate pose left the frame key at %r: the bytes this frame evaluates to"
                        " changed with the candidate" % (rows[CANDIDATE]["frame_key"],))
    if rows[DROPPED]["frame_key"] != rows[BACK_AFTER_SELECTION]["frame_key"]:
        problems.append("after the candidate was dropped the frame key did not come back (%s, it was %s)"
                        % (rows[DROPPED]["frame_key"], rows[BACK_AFTER_SELECTION]["frame_key"]))
    if rows[DROPPED]["cache"] != "hit":
        problems.append("after the candidate was dropped this frame was not answered by its own entry"
                        " (cache=%r)" % (rows[DROPPED]["cache"],))
    return problems


JUDGEMENTS = (cursor_is_not_in_the_key, scrubbing_back_is_a_hit, the_selection_is_not_in_the_frame_key,
              a_candidate_is_not_a_frame_number)


def judgement_problems(rows):
    problems = missing_steps(rows)
    if problems:
        return problems
    for judge in JUDGEMENTS:
        problems.extend(judge(rows))
    return problems


def doctor(reading, step, cell, value):
    """反证：只在判据这一侧把一行读数改坏，看它叫不叫（产品不知道有这一条）。改的是副本，别的判点不跟着坏。"""
    rows = {name: dict(row) for name, row in rows_by_name(reading).items()}
    rows[step][cell] = value
    return judgement_problems(rows)


class TheFrameKeysFollowTheViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reading = run_the_instrument()
        cls.rows = rows_by_name(cls.reading)

    def test_every_step_landed(self):
        problems = every_step_landed(self.reading)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_reading_carries_every_step(self):
        problems = missing_steps(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_cursor_is_not_in_the_frame_key(self):
        problems = cursor_is_not_in_the_key(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_scrubbing_back_is_a_hit(self):
        problems = scrubbing_back_is_a_hit(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_selection_is_not_in_the_frame_key(self):
        problems = the_selection_is_not_in_the_frame_key(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_candidate_is_not_a_frame_number(self):
        problems = a_candidate_is_not_a_frame_number(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_judgement_calls_an_outside_lie(self):
        lies = (
            (AT_B, "frame_key", self.rows[AT_A]["frame_key"] + "0"),
            (BACK_AT_A, "cache", "miss"),
            (SELECTION, "picture", self.rows[AT_A]["picture"]),
            (CANDIDATE, "cache", "hit"),
        )
        for step, cell, value in lies:
            problems = doctor(self.reading, step, cell, value)
            self.assertNotEqual(problems, [], "the judgement stayed green on a lie at %s/%s=%r" % (step, cell, value))
            print("[T413] %s/%s=%r -> %s" % (step, cell, value, " | ".join(problems)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
