#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07：同一个文件在这一次会话里加第二次，不再读第二遍、不再解析、不留第二份资产半边。

射程：产品自报的那几格（timeline_dump 报告里的 asset_parses / asset_parse_hits / asset_bytes_shared /
asset_bytes_exclusive / asset_slots / model_assets，与摘要行末尾那几列），加上盘上那份模型的字节数。

一、解析的次数不是实例的条数：一份两模型的工程（两段都 reference 同一个文件）开一趟，asset_parses 读 1、
   asset_parse_hits 读 1；两条实例各报同一个 asset_id，asset_slots 只有一行、instances 读 2。
二、资产那一半只留一份：两条实例的那一趟与一条实例的那一趟读同一个 asset_bytes_shared，而
   (shared + exclusive) 小于一条实例那一趟的两倍 —— 第二个实例没有把内存翻倍。
三、每一行说的是它自己那一份文件：asset_slots 那一行的 source_byte_count 等于盘上那个文件的字节数
   （期望值来自 os.path.getsize），model_assets 两条的 source_byte_count 都等于它。
四、摘要行把那几列加在既有列的后面，既有的那几格（model= / asset_parses= / identities=）一字不动。

反证（产品级，改答案里的值）：把 asset_parse_hits 改成 0、把 asset_bytes_shared 改成两倍，同一条判据必红
并点名那一格；同一份判据在不改的读数上是绿的，所以红的不是判据本身。

判不了什么

- 判不了"改一份实例的键之后另一份的资产身份不变"那一条的完整形状：一次编辑要发生在会话里，而命令行一趟只跑一条
  算子（`timeline_dump` 的 scrub 自己就拒绝写编辑数据）。这一票能判的是它的两半：两条实例指向同一份资产、读同一个
  资产号与同一把键（`test_301` 第二臂），而每份实例自己的键落在独占那一格里（`test_301` 第三臂：`shared` 不动、
  `exclusive` 涨）。
- 判不了"第二次加发生在同一趟进程里、并且两次之间盘上的文件被改写"：那要有会话的进程（控制端口那一条），
  而那条路的模块要进 tests/window_ledger.py 的预算表，不在本票的边界里。这一条由 test_302 按"键里带着
  盘上那一版的大小与修改时间"来判，并按那张票面写清它判不了什么。
- 不判内存的绝对值：只判两趟之间的比（同一份资产的两条实例不翻倍），不判任何一个字节数是多少。
- 不判墙钟：这一票一格时长也没有。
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

from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t301-the-second-add-parses-nothing")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
SHIFT = "2.5"
SECOND_IDENTITY = 2
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_ASSET_KEY_FROM_PATH_ONLY")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    environment = dict(os.environ)
    for name in INJECTIONS:
        environment.pop(name, None)
    for name, value in (env or {}).items():
        environment[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment)


def a_project(name, copies):
    """产品自己存一份一模型的工程，再把那一段复制成第 copies 份（挪开、各给一个新身份）。"""
    one = work(name + "-one.project.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--profile", "none",
                   "--no-frame-cache", "--scrub", "0", "--output", work(name + "-seed.timeline.json"),
                   "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the setup needs a project and the product would not write one:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    with open(one, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(one)
    if len(segments) != 1:
        raise AssertionError("the setup project holds %d model object(s), not 1" % len(segments))
    segment = segments[0]
    if copies == 1:
        return one, [MODEL]
    shifted = segment.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % SHIFT, 1)
    renamed = with_another_identity(shifted, SECOND_IDENTITY)
    if shifted == segment or renamed == shifted:
        raise AssertionError("the copied model segment did not move or carries no identity to change")
    target = work(name + "-models.project.json")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target, [MODEL, MODEL]


def a_run(project, name, env=None):
    report = work(name + ".timeline.json")
    proc = run_cli("timeline_dump", "--project-load", project, "--scrub", "0", "--output", report, env=env)
    if proc.returncode != 0:
        raise AssertionError("the dump of %r ended rc=%d, so the cells this module judges were never written:"
                             "\n%s\n%s" % (project, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "project": project}


def number_of(document, key, where):
    value = document.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the report carries no whole number in %r (it reads %r): the parse count, the"
                             " hit count and the two byte accounts have to be cells of their own"
                             % (where, key, value))
    return value


def rows_of(document, key, where):
    rows = document.get(key)
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no %r rows (it reads %r)" % (where, key, rows))
    return rows


def instances_on_disk(document):
    segments = document.get("project", {}).get("model_references")
    return len(segments) if isinstance(segments, list) else None


def parse_problems(run, on_disk, where):
    """一：两条同文件的实例只解析一次，第二条命中。"""
    problems = []
    document = run["document"]
    instances = document.get("instances")
    if instances != 2:
        problems.append("%s: the reading says this run holds %r instance(s), expected 2: the arm this criterion"
                        " needs did not happen" % (where, instances))
    if on_disk != 2:
        problems.append("%s: the project names %r model reference(s), expected 2" % (where, on_disk))
    parses = number_of(document, "asset_parses", where)
    hits = number_of(document, "asset_parse_hits", where)
    if parses != 1:
        problems.append("%s: asset_parses=%d, expected 1: one file is read and parsed once however many instances"
                        " of it the pool holds" % (where, parses))
    if hits != 1:
        problems.append("%s: asset_parse_hits=%d, expected 1: the second instance is answered from the asset this"
                        " session already parsed" % (where, hits))
    return problems


def one_asset_problems(run, where):
    """一、三：两条实例指向同一份资产，那一行说的是盘上那个文件。"""
    problems = []
    document = run["document"]
    slots = rows_of(document, "asset_slots", where)
    if len(slots) != 1:
        problems.append("%s: the report carries %d asset slot(s), expected 1: one file is one asset"
                        % (where, len(slots)))
    else:
        slot = slots[0]
        if slot.get("instances") != 2:
            problems.append("%s: the asset slot stands for %r instance(s), expected 2" % (where, slot.get("instances")))
        on_disk = os.path.getsize(os.path.join(ROOT, MODEL))
        if slot.get("source_byte_count") != on_disk:
            problems.append("%s: the asset slot says the file holds %r byte(s), the file on disk holds %d: the"
                            " source bytes are the bytes on disk"
                            % (where, slot.get("source_byte_count"), on_disk))
    rows = rows_of(document, "model_assets", where)
    if len(rows) != 2:
        problems.append("%s: the report carries %d per-model asset row(s), expected 2" % (where, len(rows)))
        return problems
    ids = [row.get("asset_id") for row in rows]
    if ids[0] != ids[1] or ids[0] in (None, 0):
        problems.append("%s: the two instances of one file report asset ids %r: they stand for one shared asset,"
                        " so they read one number" % (where, ids))
    on_disk = os.path.getsize(os.path.join(ROOT, MODEL))
    for row in rows:
        if row.get("source_byte_count") != on_disk:
            problems.append("%s: the instance at index %r says the asset holds %r byte(s), the file on disk holds"
                            " %d" % (where, row.get("index"), row.get("source_byte_count"), on_disk))
    return problems


def memory_problems(one_run, two_run, where):
    """二：第二条实例不把内存翻倍。"""
    problems = []
    one = one_run["document"]
    two = two_run["document"]
    one_shared = number_of(one, "asset_bytes_shared", where + " (one instance)")
    two_shared = number_of(two, "asset_bytes_shared", where + " (two instances)")
    one_exclusive = number_of(one, "asset_bytes_exclusive", where + " (one instance)")
    two_exclusive = number_of(two, "asset_bytes_exclusive", where + " (two instances)")
    if one_shared <= 0:
        problems.append("%s: the one-instance run reports %d shared asset byte(s): there is no asset to share, so"
                        " this arm would spin on nothing" % (where, one_shared))
    if two_shared != one_shared:
        problems.append("%s: one instance reports %d shared asset byte(s) and two instances of the same file"
                        " report %d: the asset half is held once, so the account does not grow with the instance"
                        " count" % (where, one_shared, two_shared))
    if (two_shared + two_exclusive) >= 2 * (one_shared + one_exclusive):
        problems.append("%s: one instance holds %d byte(s) and two instances of the same file hold %d: the second"
                        " instance costs a whole asset again, so the memory doubles with the instance count"
                        % (where, one_shared + one_exclusive, two_shared + two_exclusive))
    if two_exclusive <= one_exclusive:
        problems.append("%s: two instances hold %d exclusive byte(s) and one instance holds %d: the motion and the"
                        " pose of the second instance have to show up somewhere"
                        % (where, two_exclusive, one_exclusive))
    return problems


def summary_cells(run):
    lines = [line for line in run["stdout"].splitlines() if "timeline dump: wrote " in line]
    return lines[-1] if lines else ""


class TheSecondAddOfOneFileTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.one_project, _ = a_project("t301-one", 1)
        cls.two_project, cls.two_files = a_project("t301-two", 2)
        cls.one = a_run(cls.one_project, "t301-one")
        cls.two = a_run(cls.two_project, "t301-two")

    def test_the_second_instance_of_one_file_is_not_parsed_again(self):
        problems = parse_problems(self.two, instances_on_disk(self.two["document"]), "two instances of one file")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T301] A: instances=%r asset_parses=%r asset_parse_hits=%r"
              % (self.two["document"].get("instances"), self.two["document"].get("asset_parses"),
                 self.two["document"].get("asset_parse_hits")))

    def test_the_two_instances_stand_for_one_asset(self):
        problems = one_asset_problems(self.two, "two instances of one file")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T301] B: slots=%r rows=%r"
              % (self.two["document"].get("asset_slots"), self.two["document"].get("model_assets")))

    def test_the_second_instance_does_not_double_the_memory(self):
        problems = memory_problems(self.one, self.two, "one file, one and two instances")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T301] C: one=%d+%d two=%d+%d"
              % (self.one["document"].get("asset_bytes_shared", 0), self.one["document"].get("asset_bytes_exclusive", 0),
                 self.two["document"].get("asset_bytes_shared", 0), self.two["document"].get("asset_bytes_exclusive", 0)))

    def test_the_summary_line_carries_the_new_cells_at_its_end(self):
        problems = []
        line = summary_cells(self.two)
        if not line:
            problems.append("the timeline dump printed no summary line at all")
        else:
            for cell in (" model=", " asset_parses=", " identities="):
                if cell not in line:
                    problems.append("the summary line lost the cell %r it already had: %r" % (cell, line[-320:]))
            for cell in (" asset_parse_hits=", " asset_bytes_shared=", " asset_bytes_exclusive="):
                if cell not in line:
                    problems.append("the summary line carries no %r cell: %r" % (cell.strip(), line[-320:]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T301] D: %s" % line[-200:])


class TheCellsCanGoRedTest(unittest.TestCase):
    """反证（产品级，改答案里的值）：改一格，同一条判据必红并点名那一格。"""

    @classmethod
    def setUpClass(cls):
        cls.one_project, _ = a_project("t301-red-one", 1)
        cls.two_project, _ = a_project("t301-red-two", 2)
        cls.one = a_run(cls.one_project, "t301-red-one")
        cls.two = a_run(cls.two_project, "t301-red-two")

    def test_a_run_that_says_it_parsed_nothing_twice_is_red(self):
        document = json.loads(json.dumps(self.two["document"]))
        document["asset_parse_hits"] = 0
        red = parse_problems({"document": document}, instances_on_disk(document), "a doctored reading")
        self.assertTrue(red, "a reading that says the second instance of one file hit nothing is still judged as fine")
        self.assertIn("asset_parse_hits", " ".join(red))
        print("[T301] E: %s" % red[0][:160])

    def test_a_run_that_says_the_asset_was_held_twice_is_red(self):
        document = json.loads(json.dumps(self.one["document"]))
        document["asset_bytes_shared"] = 2 * number_of(document, "asset_bytes_shared", "a doctored reading")
        red = memory_problems({"document": document}, self.two, "a doctored reading")
        self.assertTrue(red, "two instances that each hold a whole asset again are still judged as fine")
        self.assertIn("shared asset byte", " ".join(red))
        print("[T301] F: %s" % red[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
