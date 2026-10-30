#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""身份表：每一个会拿身份做决定的地方，答得出"它回答哪一件事、谁推进它、谁读它、什么让它失效"，
并且指得出读它的那条测试。

表以代码里的类型与字段固定（session/identity_table.h 的枚举与声明表），读数只有那一份：timeline_dump
的报告里 identities 那一段，摘要行末尾有一格 identities=<行数>。本模块只读那份读数、它指到的那几份测试
（tests/ 下的文本，不是 src/ 下的），以及它写下的字节。

五条判据：

一、包含式：这一批点名的那十四个身份每个各有一行（一个不少）；没有第二个行说同一个名字。多出来的行不判，
   加一个身份不必改这一条。
二、每一行都答得出那四件事，并且有一个 per_model：它回答哪一件事（answers）、谁推进它（advanced_by 至少
   一处）、谁读它（read_by 至少一处）、什么让它失效（invalidated_by 非空）。
三、形状含模型维度：一条读数是"一条模型一格"的那些行（逐模型编辑版本、姿态号、逐实例骨矩阵流、帧缓存条目
   的逐模型键、逐模型蒙皮号）必须 per_model=true；整批那几行必须 per_model=false。
四、每一行都指得到读它的那条测试：reader_test 写的是 tests/<文件>.py::<类>::<方法>；那个文件在、那个类在、
   那个方法也在（一行真代码里的 def，不是被注掉的那一行）。这一条红的时候点名的是那一行没人读。
五、推进点那一个数（票 01 立的那一条）：除了 ik_graph_slot 那一处，每一个身份都只有一个推进点；读数里
   那一格（advancing_points）与它自己列出来的那些名字的个数相同。摘要行末尾那一个数（identities=<行数>）
   与表自己的行数相同。

改形的理由（原来判什么 / 改成判什么 / 为什么不是弱化）

- 一：原来判"名字集合恰好等于那十一个"。改成"这一批点名的十四个都在、没有重名的"。
  不是弱化：原来那一条能抓的两件真事（少一行、一行写两次）都还在，而"多一行"不再是红 —— 那是产品可以合法
  做的事（加一个身份），原来那一条会把它判红，正是测试准则里"判据不能泛化"说的那一种。
- 四：新加的那一条比原来强：原来 read_by 只是一串符号名，谁都不能证明它有读者；现在每一行都带着一条测试的
  指针，而那条测试在不在、是不是被注掉了，由本模块当场读盘回答。
- 三：新加的那一条把"形状含模型维度"变成一格可读的 bool，不是一句散文。
- 五：票 14 把 skin_serial 从点名表里挪到"恰好一个推进点"那一档。原来判什么：它有两个推进点
  （SkeletonEvaluator::skin() 与 note_the_summary_skinned_the_model()），表里逐字列着、本模块按名钉住。
  改成判什么：它只许有一个，而且必须是蒙皮那一处；多一个就红。为什么不是弱化：点名表是"收不成的那些"的
  清单，把一张收成了的票从里面拿出来，判的是更强的那一条（一票一个推进点），而钉住那两个名字的那条断言
  换成了钉住那一个名字。

反证（改答案里的值）：删掉一行、把某一行的 answers 掏空、给某一行的 advanced_by 添第二个名字、把某一行的
reader_test 指到一个不存在的方法、把某一行的 per_model 说反，同一条判据必红并点名那一行；同一份判据在不改
的读数上是绿的。另一次反证是把一条读者测试真的注掉（原始红输出在票的 Report 里）。

判不了什么

- 判不了"代码里真的只有这一处推进它"：那件事只有编译器/链接期说得出口，而这张表是声明。这一票把能收的收成
  了一处，收不成的写在表里与票面里。谁要是新添第二个推进点而不改这张表，本模块看不出来。
- 判不了"表里那些名字与代码里的符号仍然同名"：不读 src/ 的文本，这一条没有读数可判。
- 判不了读它的那条测试真的读了这一格：指针证明那条测试在、没被注掉；它读的到底是哪一格由那条测试自己判。
  要判这一件事就得读那条测试的正文并猜它读的是哪一格，那是措辞。
- 判不了"这一行写了却永远不被推进"：那一格是声明，不是计数。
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

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t289-identity-table")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH",
              "MMDM_CACHE_COUNTS_FROM_THE_BATCH", "MMDM_SKIN_SERIAL_FROZEN")

#: 这一批点名的十四个身份（包含式：多出来的行不判，少一个就是红）。
WANTED = ("edit_version", "model_edit_version", "gesture_version", "pose_serial", "asset_identity",
          "batch_identity", "offscreen_device", "model_identity", "ik_graph_slot", "frame_cache_entry",
          "session_sequence", "bone_matrix_stream", "frame_cache_model_key", "skin_serial")
#: 形状含模型维度：这几行的一条读数是一条模型一格。
PER_MODEL = ("model_edit_version", "pose_serial", "bone_matrix_stream", "frame_cache_model_key", "skin_serial")
#: 整批一格的那几行。
NOT_PER_MODEL = ("edit_version", "gesture_version", "asset_identity", "batch_identity", "offscreen_device",
                 "model_identity", "ik_graph_slot", "frame_cache_entry", "session_sequence")
#: 这一票收不成一个推进点的那些：表里自己列了几个，票面 判不了什么 那一节点了名。
#: skin_serial 在票 14 收成了一个：那一份蒙皮只有一个号，也只有一个推进点（蒙皮那一处），所以它落到下面
#: "恰好一个"那一档里，不再在点名表里。
MANY_ADVANCING_POINTS = {
    "ik_graph_slot": ("TimelineSession::grow_the_graph_slots()", "TimelineSession::move_the_model_slot()"),
}
READER_TEST = re.compile(r"^(?P<path>tests/[A-Za-z0-9_]+\.py)::(?P<klass>[A-Za-z_][A-Za-z0-9_]*)::"
                         r"(?P<method>[A-Za-z_][A-Za-z0-9_]*)$")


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


def test_body(path, klass, method):
    """那一条测试的正文：从它的 def 那一行到同缩进的下一个 def / class（被注掉的行不算）。"""
    full = os.path.join(ROOT, path)
    if not os.path.isfile(full):
        return None
    with open(full, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    at = None
    for index, line in enumerate(lines):
        if re.match(r"^class\s+%s\b" % re.escape(klass), line):
            at = index
            break
    if at is None:
        return None
    start = None
    for index in range(at + 1, len(lines)):
        if re.match(r"^\s*def\s+%s\s*\(" % re.escape(method), lines[index]):
            start = index
            break
        if re.match(r"^class\s", lines[index]):
            return None
    if start is None:
        return None
    body = [lines[start]]
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if re.match(r"^\s*(def|class)\s", line):
            break
        body.append(line)
    return "\n".join(body)


def names_problems(document, where):
    """一：这一批点名的那些都在，没有第二个行说同一个名字。"""
    problems = []
    names = [row.get("name") for row in the_table(document, where)]
    missing = [name for name in WANTED if name not in names]
    if missing:
        problems.append("%s: the identity table names %r; the identities this batch has to register are %r"
                        " (missing %r)" % (where, names, list(WANTED), missing))
    for name in set(names):
        if names.count(name) > 1:
            problems.append("%s: the identity %r is registered %d times: one identity, one row"
                            % (where, name, names.count(name)))
    return problems


def answer_problems(document, where):
    """二：每一行都答得出那四件事，外加一个 per_model。"""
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
        if not isinstance(row.get("per_model"), bool):
            problems.append("%s: %r does not say whether one reading of it is one cell per model (per_model=%r)"
                            % (where, name, row.get("per_model")))
        if not isinstance(row.get("has_a_reading"), bool):
            problems.append("%s: %r does not say whether a reading of it exists (has_a_reading=%r)"
                            % (where, name, row.get("has_a_reading")))
    return problems


def shape_problems(document, where):
    """三：形状含模型维度。"""
    problems = []
    rows = dict((row.get("name"), row) for row in the_table(document, where))
    for name in PER_MODEL:
        row = rows.get(name)
        if row is None:
            continue
        if row.get("per_model") is not True:
            problems.append("%s: %r answers with one number per model today, and its row says per_model=%r"
                            % (where, name, row.get("per_model")))
    for name in NOT_PER_MODEL:
        row = rows.get(name)
        if row is None:
            continue
        if row.get("per_model") is not False:
            problems.append("%s: %r answers for the whole batch, and its row says per_model=%r"
                            % (where, name, row.get("per_model")))
    return problems


def reader_problems(document, where):
    """四：每一行都指得到读它的那条测试（文件、类、方法都在，方法那一行是真代码）。"""
    problems = []
    for row in the_table(document, where):
        name = row.get("name")
        pointer = row.get("reader_test")
        if not isinstance(pointer, str) or not pointer.strip():
            problems.append("%s: %r names no test that reads it (reader_test=%r): an identity nobody reads is not"
                            " one" % (where, name, pointer))
            continue
        found = READER_TEST.match(pointer)
        if found is None:
            problems.append("%s: %r names a reader test %r that is not tests/<file>.py::<class>::<method>"
                            % (where, name, pointer))
            continue
        body = test_body(found.group("path"), found.group("klass"), found.group("method"))
        if body is None:
            problems.append("%s: %r is read by %r, and that test is not there (the file or the class or the"
                            " method it names has no line of live code): the table says this identity has a"
                            " reader and nothing reads it" % (where, name, pointer))
    return problems


def advancing_problems(document, where):
    """五：除点过名的那两处以外，每个身份只有一个推进点；那一格与它自己列出来的名字个数相同。"""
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
        wanted = MANY_ADVANCING_POINTS.get(name, None)
        if wanted is None:
            if len(advanced) != 1:
                problems.append("%s: %r declares %d advancing point(s) %r, expected exactly 1: an identity with"
                                " two advancing points has two homes"
                                % (where, name, len(advanced), advanced))
        elif tuple(advanced) != wanted:
            problems.append("%s: %r is one of the identities this ticket could not collapse, and its advancing"
                            " points are %r, expected %r" % (where, name, advanced, list(wanted)))
    return problems


def summary_problems(stdout, document, where):
    """摘要行末尾说这一份表有几行。"""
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

    def test_every_identity_this_batch_names_is_registered_once(self):
        """一：这一批点名的十四个身份都在，各一行。"""
        problems = names_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] A: %r" % [row["name"] for row in self.reading["document"]["identities"]])

    def test_every_row_answers_the_four_questions(self):
        """二：每一行都答得出那四件事。"""
        problems = answer_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] B: %d row(s), each with answers / advanced_by / read_by / invalidated_by / per_model"
              % len(self.reading["document"]["identities"]))

    def test_the_shape_of_the_model_dimensioned_rows_says_per_model(self):
        """三：形状含模型维度。"""
        problems = shape_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] C: per_model %r"
              % [(row["name"], row["per_model"]) for row in self.reading["document"]["identities"]])

    def test_every_row_points_at_a_live_test_that_reads_it(self):
        """四：每一行都指得到一条活着的测试。"""
        problems = reader_problems(self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] D: readers %r" % [(row["name"], row["reader_test"].split("::")[-1])
                                        for row in self.reading["document"]["identities"]])

    def test_every_identity_has_one_advancing_point(self):
        """五：除点过名的那两处以外，每个身份只有一个推进点；摘要行那一格与行数相同。"""
        problems = advancing_problems(self.reading["document"], "this run")
        problems += summary_problems(self.reading["stdout"], self.reading["document"], "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T289] E: advancing points %r"
              % [(row["name"], row["advancing_points"]) for row in self.reading["document"]["identities"]])


class TheIdentityTableCanGoRedTest(unittest.TestCase):
    """反证（改答案里的值）：动一行，同一条判据必红并点名那一行。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def doctored(self):
        return json.loads(json.dumps(self.reading["document"]))

    def test_a_missing_row_is_red(self):
        document = self.doctored()
        document["identities"] = [row for row in document["identities"] if row["name"] != "batch_identity"]
        red = names_problems(document, "a doctored reading")
        self.assertTrue(red, "an identity that is not registered at all is still judged as fine")
        self.assertIn("batch_identity", " ".join(red))
        print("[T289] F: %s" % red[0][:200])

    def test_a_row_with_no_answer_is_red(self):
        document = self.doctored()
        document["identities"][0]["answers"] = ""
        red = answer_problems(document, "a doctored reading")
        self.assertTrue(red, "a row that answers nothing is still judged as fine")
        self.assertIn(document["identities"][0]["name"], " ".join(red))
        print("[T289] G: %s" % red[0][:200])

    def test_a_second_advancing_point_is_red(self):
        document = self.doctored()
        for row in document["identities"]:
            if row["name"] == "edit_version":
                row["advanced_by"] = row["advanced_by"] + ["another_edit_door()"]
                row["advancing_points"] = len(row["advanced_by"])
        red = advancing_problems(document, "a doctored reading")
        self.assertTrue(red, "an identity with two advancing points is still judged as fine")
        self.assertIn("edit_version", " ".join(red))
        print("[T289] H: %s" % red[0][:200])

    def test_a_row_whose_reader_test_is_not_there_is_red(self):
        document = self.doctored()
        for row in document["identities"]:
            if row["name"] == "skin_serial":
                row["reader_test"] = ("tests/test_289_the_identity_table.py::TheIdentityTableTest::"
                                      "test_a_method_this_file_never_had")
        red = reader_problems(document, "a doctored reading")
        self.assertTrue(red, "an identity whose reader test is not there is still judged as read")
        self.assertIn("skin_serial", " ".join(red))
        print("[T289] I: %s" % red[0][:200])

    def test_a_row_whose_shape_forgot_the_model_dimension_is_red(self):
        document = self.doctored()
        for row in document["identities"]:
            if row["name"] == "frame_cache_model_key":
                row["per_model"] = False
        red = shape_problems(document, "a doctored reading")
        self.assertTrue(red, "a per-model identity that says it is one batch cell is still judged as fine")
        self.assertIn("frame_cache_model_key", " ".join(red))
        print("[T289] J: %s" % red[0][:200])


if __name__ == "__main__":
    unittest.main(verbosity=2)
