#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01 的身份表：每一个会拿身份做决定的地方，答得出"它回答哪一件事、谁推进它、谁读它、什么让它失效"。

表以代码里的类型与字段固定（session/identity_table.h 的枚举与声明表），读数只有那一份：timeline_dump
的报告里 identities 那一段，摘要行末尾有一格 identities=<行数>。本模块只读那份读数与它写下的字节。

四条判据：

一、那八个身份一个不少、也一个不多：编辑版本、候选姿态版本、姿态号、资产身份、批次身份、离屏设备、逐模型号、
   逐模型约束图槽、帧缓存条目、会话序号（十个名字，每个恰好一行）。
二、每一行都答得出那四件事：它回答哪一件事（answers）、谁推进它（advanced_by 至少一处）、谁读它（read_by
   至少一处）、什么让它失效（invalidated_by 非空）；行的名字与序号一一对上，没有第二行说同一个名字。
三、推进点那一个数：除了逐模型约束图槽（它由"长出那一格"与"跟着实例挪位置"两处推进，这一票收不成一处，
   票面 ## 判不了什么 里点了名），每一个身份都只有一个推进点；读数里那一格（advancing_points）与它自己
   列出来的那些名字的个数相同。
四、离屏设备那一行是唯一的例外，也是它自己说出来的：它今天没有读数（has_a_reading=false），没有推进点
   （这一票不改设备），并且它是唯一这样的行 —— 08 才给它出口。

反证（产品级，改答案里的值）：删掉一行、把某一行的 answers 掏空、给某一行的 advanced_by 添第二个名字，
同一条判据必红并点名那一行；同一份判据在不改的读数上是绿的。

判不了什么

- 判不了"代码里真的只有这一处推进它"：那件事只有编译器/链接期说得出口，而这张表是声明。这一票把能收的
  收成了一处（逐模型号的游标、手势版本、驻留状态的那一对版本、会话序号），收不成的写在表里与票面里。
  谁要是新添第二个推进点而不改这张表，本模块看不出来。
- 判不了"表里那些名字与代码里的符号仍然同名"：不读 src/ 的文本，这一条没有读数可判。
- 判不了离屏设备的创建次数：它属于 08（本模块只判"这一行登记了、并且自己说没有读数"）。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t289-identity-table")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH")

#   票面点名的那十个身份（名字就是读数里那一格）。
WANTED = ("edit_version", "gesture_version", "pose_serial", "asset_identity", "batch_identity",
          "offscreen_device", "model_identity", "ik_graph_slot", "frame_cache_entry", "session_sequence")
#   这一票收不成一个推进点的那些：表里自己列了几个，票面 ## 判不了什么 里点了名。
MANY_ADVANCING_POINTS = {"ik_graph_slot": ("TimelineSession::grow_the_graph_slots()",
                                           "TimelineSession::move_the_model_slot()")}
#   今天没有读数的那些（08 才给出口）：它们说 has_a_reading=false，并且不许有推进点。
NO_READING = ("offscreen_device",)


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


_RUN = []


def the_run():
    """一趟最小的时间轴：这份报告带着身份表那一段与摘要行的那一格。"""
    if _RUN:
        return _RUN[0]
    report = work("identities.timeline.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--profile", "none", "--scrub", "0",
                   "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the dump ended rc=%d, so the identity table this module judges was never written:"
                             "\n%s\n%s" % (proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        reading = json.load(handle)
    _RUN.append({"document": reading, "stdout": proc.stdout})
    return _RUN[0]


def the_table(document, where):
    rows = document.get("identities")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no identities section (it reads %r): every identity this"
                             " session decides with has to be registered in one place" % (where, rows))
    return rows


def names_problems(document, where):
    """一：那十个身份一个不少、一个不多，各一行。"""
    problems = []
    names = [row.get("name") for row in the_table(document, where)]
    if sorted(names) != sorted(WANTED):
        missing = [name for name in WANTED if name not in names]
        extra = [name for name in names if name not in WANTED]
        problems.append("%s: the identity table names %r; the identities this ticket has to register are %r"
                        " (missing %r, not asked for %r)" % (where, names, list(WANTED), missing, extra))
    for name in set(names):
        if names.count(name) > 1:
            problems.append("%s: the identity %r is registered %d times: one identity, one row"
                            % (where, name, names.count(name)))
    return problems


def answer_problems(document, where):
    """二：每一行都答得出那四件事。"""
    problems = []
    for row in the_table(document, where):
        name = row.get("name")
        answers = row.get("answers")
        if not isinstance(answers, str) or not answers.strip():
            problems.append("%s: %r does not answer what it is about (answers=%r)" % (where, name, answers))
        advanced = row.get("advanced_by")
        if not isinstance(advanced, list):
            problems.append("%s: %r carries no list of advancing points (it reads %r)" % (where, name, advanced))
        readers = row.get("read_by")
        if not isinstance(readers, list) or not readers or not all(isinstance(one, str) and one.strip()
                                                                   for one in readers):
            problems.append("%s: %r names no reader (read_by=%r): an identity nobody reads is not one"
                            % (where, name, readers))
        invalidated = row.get("invalidated_by")
        if not isinstance(invalidated, str) or not invalidated.strip():
            problems.append("%s: %r does not say what makes it stale (invalidated_by=%r)"
                            % (where, name, invalidated))
        if not isinstance(row.get("has_a_reading"), bool):
            problems.append("%s: %r does not say whether a reading of it exists (has_a_reading=%r)"
                            % (where, name, row.get("has_a_reading")))
    return problems


def advancing_problems(document, where):
    """三：除点过名的那一个以外，每个身份只有一个推进点；那一格与它自己列出来的名字个数相同。"""
    problems = []
    for row in the_table(document, where):
        name = row.get("name")
        advanced = row.get("advanced_by")
        if not isinstance(advanced, list):
            continue
        declared = row.get("advancing_points")
        if declared != len(advanced):
            problems.append("%s: %r says advancing_points=%r and lists %d name(s): the count is the length of"
                            " that list, not a second number" % (where, name, declared, len(advanced)))
        if name in NO_READING:
            if advanced:
                problems.append("%s: %r has no reading today and this ticket builds nothing for it, so it must"
                                " declare no advancing point (it declares %r)" % (where, name, advanced))
            continue
        wanted = MANY_ADVANCING_POINTS.get(name, None)
        if wanted is None:
            if len(advanced) != 1:
                problems.append("%s: %r declares %d advancing point(s) %r, expected exactly 1: an identity with"
                                " two advancing points has two homes"
                                % (where, name, len(advanced), advanced))
        elif tuple(advanced) != wanted:
            problems.append("%s: %r is the one identity this ticket could not collapse, and its two advancing"
                            " points are %r, expected %r" % (where, name, advanced, list(wanted)))
    return problems


def no_reading_problems(document, where):
    """四：离屏设备那一行是唯一的"今天没有读数"，它自己说出来，并且没有推进点（08 才给它出口）。"""
    problems = []
    rows = the_table(document, where)
    without = [row.get("name") for row in rows if row.get("has_a_reading") is False]
    if sorted(without) != sorted(NO_READING):
        problems.append("%s: the identities without a reading today are %r, expected %r: a cell that is judged"
                        " and a cell that is not have to be told apart by the reading itself"
                        % (where, without, list(NO_READING)))
    for row in rows:
        if row.get("name") in NO_READING and row.get("advanced_by"):
            problems.append("%s: %r has no reading today and still claims the advancing point(s) %r: this ticket"
                            " changes no device, so it registers the identity and counts nothing"
                            % (where, row.get("name"), row.get("advanced_by")))
    return problems


def summary_problems(stdout, document, where):
    """读数的那一格：摘要行末尾说这一份表有几行。"""
    problems = []
    lines = [line for line in (stdout or "").splitlines() if "timeline dump: wrote " in line]
    if not lines:
        return ["%s: the run printed no summary line at all" % where]
    wanted = "identities=%d" % len(the_table(document, where))
    if wanted not in lines[-1]:
        problems.append("%s: the summary line carries no %r cell (it reads %r)" % (where, wanted, lines[-1][-300:]))
    return problems


class TheIdentityTableTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_every_identity_is_registered_once(self):
        """一：那十个身份一个不少、一个不多。"""
        problems = names_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] A: %r" % [row["name"] for row in self.reading["document"]["identities"]])

    def test_every_row_answers_the_four_questions(self):
        """二：每一行都答得出那四件事。"""
        problems = answer_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] B: %d row(s), each with answers / advanced_by / read_by / invalidated_by"
              % len(self.reading["document"]["identities"]))

    def test_every_identity_has_one_advancing_point(self):
        """三：除点过名的那一个以外，每个身份只有一个推进点。"""
        problems = advancing_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] C: advancing points %r"
              % [(row["name"], row["advancing_points"]) for row in self.reading["document"]["identities"]])

    def test_the_offscreen_device_is_the_only_identity_without_a_reading(self):
        """四：离屏设备登记了，但它今天没有读数（08 才给它出口）。"""
        problems = no_reading_problems(self.reading["document"], "this run")
        problems += summary_problems(self.reading["stdout"], self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] D: identities=%d, no reading yet: %r"
              % (len(self.reading["document"]["identities"]), list(NO_READING)))


class TheIdentityTableCanGoRedTest(unittest.TestCase):
    """反证（产品级，改答案里的值）：动一行，同一条判据必红并点名那一行。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def doctored(self):
        return json.loads(json.dumps(self.reading["document"]))

    def test_a_removed_row_is_red(self):
        document = self.doctored()
        document["identities"] = [row for row in document["identities"] if row["name"] != "batch_identity"]
        red = names_problems(document, "a doctored reading")
        self.assertTrue(red, "an identity that is not registered at all is still judged as fine")
        self.assertIn("batch_identity", " ".join(red))
        print("[T289] E: %s" % red[0][:160])

    def test_a_row_with_no_answer_is_red(self):
        document = self.doctored()
        document["identities"][0]["answers"] = ""
        red = answer_problems(document, "a doctored reading")
        self.assertTrue(red, "a row that answers nothing is still judged as fine")
        self.assertIn(document["identities"][0]["name"], " ".join(red))
        print("[T289] F: %s" % red[0][:160])

    def test_a_second_advancing_point_is_red(self):
        document = self.doctored()
        for row in document["identities"]:
            if row["name"] == "edit_version":
                row["advanced_by"] = row["advanced_by"] + ["another_edit_door()"]
                row["advancing_points"] = len(row["advanced_by"])
        red = advancing_problems(document, "a doctored reading")
        self.assertTrue(red, "an identity with two advancing points is still judged as fine")
        self.assertIn("edit_version", " ".join(red))
        print("[T289] G: %s" % red[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
