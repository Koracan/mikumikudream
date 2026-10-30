#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的帧缓存账：命中与失效按模型各一格。

一份两模型的工程（产品自己存出来的那一份：tests/two_model_project_support.py，帧缓存开着）走一趟产品自己的
timeline_dump：scrub 0,0 —— 第 0 帧算一次、再命中一次，中间什么都没有编辑。

两条判据：

一、那两格在，而且一条模型一格：cache_hits_by_model 与 cache_invalidations_by_model 的长度都等于这一份工程
   的模型数，每一格都是整数；命中格的和不少于整批命中（cache_hits）乘以模型数 —— 整批的每一次命中都是"整条
   条目作答"，它给每一份模型各算一次，只有"这一条只答得出一部分模型"的那几次会让和更大（那一趟没有编辑，
   所以它的和恰好等于积）。
二、那两格各自答什么：静的那一趟命中 1,1、失效 0,0。

期望值从哪来：模型数由报告自己那一段（instances）回答；"这一趟真的命中过一次"由整批那一格（cache_hits）回答，
不是本模块自己数出来的。

判不了什么

- 不判"一次编辑让哪一份模型的答案没了"：原先那一臂靠一条注入（$MMDM_TIMELINE_WRITE_EDIT）在 scrub 中途往
   动作里写一个键，那条注入是产品里的一条错误分支，已经删掉；从外面伪造不出"一次真的写下的编辑"，所以那一臂
   （以及它的注入反证两臂）连正控一起删了。同一件事由 tests/test_357（一次 --edit-key 编辑之后哪一份模型的条目
   没了）与 tests/test_305 判。
- 不判"条目该不该整条作废"：那是这一条两格之外的判定。
- 不判墙钟、不判内存：一条也没有。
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
from two_model_project_support import two_instance_project  # noqa: E402

TMP = tmp_root.tmp_dir("t324-cache-one-model-at-a-time")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
QUIET_SCRUB = "0,0"
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)
HITS_CELL = "cache_hits_by_model"
LOST_CELL = "cache_invalidations_by_model"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, env_extra=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(env_extra or {})
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


_PROJECT = {}


def the_two_model_project():
    """帧缓存开着的一份两模型工程：产品自己存一份一模型的，再把那一段拼成第二份。"""
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), CLI,
                                            os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox,
                                            frame_cache=True)
    return _PROJECT["path"]


def a_run(label, scrub):
    report = work(label + ".timeline.json")
    proc = run_cli("timeline_dump", "--project-load", the_two_model_project(), "--scrub", scrub,
                   "--output", report)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}


_RUNS = {}


def quiet_run():
    if "quiet" not in _RUNS:
        _RUNS["quiet"] = a_run("quiet", QUIET_SCRUB)
    return _RUNS["quiet"]


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def rows_of(document, cell, where):
    rows = document.get(cell)
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no %r rows (it reads %r): the per-model account this ticket"
                             " is about cannot be read at all" % (where, cell, rows))
    for index, value in enumerate(rows):
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: %s[%d] is not a whole number (it reads %r)"
                                 % (where, cell, index, value))
    return rows


def models_of(document, where):
    count = document.get("instances")
    if not isinstance(count, int) or isinstance(count, bool) or count < 2:
        raise AssertionError("%s: this run holds %r instance(s) and this module needs two" % (where, count))
    return count


def shape_problems(run, where, answered_in_full=None):
    """一：那两格在，一条模型一格；命中格的和不少于整批命中 x 模型数。"""
    problems = []
    document = run["document"]
    models = models_of(document, where)
    for cell in (HITS_CELL, LOST_CELL):
        rows = rows_of(document, cell, where)
        if len(rows) != models:
            problems.append("%s: %s carries %d cell(s) for %d model(s): one reading of it is one cell per model"
                            % (where, cell, len(rows), models))
    batch_hits = document.get("cache_hits")
    if not isinstance(batch_hits, int) or isinstance(batch_hits, bool):
        raise AssertionError("%s: the report carries no whole number in 'cache_hits' (it reads %r)"
                             % (where, batch_hits))
    hits = rows_of(document, HITS_CELL, where)
    if sum(hits) < batch_hits * models:
        problems.append("%s: the per-model hits sum to %d and the batch cell says %d hit(s) over %d model(s): one"
                        " answered frame is one hit for every model its entry carries, so the two readers of that"
                        " one record cannot disagree below that" % (where, sum(hits), batch_hits, models))
    if answered_in_full and sum(hits) != batch_hits * models:
        problems.append("%s: the per-model hits sum to %d and the batch cell says %d hit(s) over %d model(s): this"
                        " run edits nothing after its entries were made, so every answer it got was a whole entry"
                        " and the sum is exactly the product" % (where, sum(hits), batch_hits, models))
    return problems


def quiet_problems(run, where):
    """二（上半）：静的那一趟 —— 命中 1,1、失效 0,0。"""
    problems = []
    models = models_of(run["document"], where)
    hits = rows_of(run["document"], HITS_CELL, where)
    lost = rows_of(run["document"], LOST_CELL, where)
    if run["returncode"] != 0:
        problems.append("%s: the quiet run ended rc=%d and it edits nothing: %s"
                        % (where, run["returncode"], fold(run["stdout"] + run["stderr"])))
    if len(hits) == models and hits != [1] * models:
        problems.append("%s: the per-model hits read %r, expected %r: this run reaches the first frame twice with"
                        " nothing edited in between, and that one answer is one hit for each model"
                        % (where, hits, [1] * models))
    if len(lost) == models and lost != [0] * models:
        problems.append("%s: the per-model invalidations read %r, expected %r: nothing in this run took an entry"
                        " away" % (where, lost, [0] * models))
    return problems


class TheCacheAccountsOneModelAtATimeTest(unittest.TestCase):
    """一、二：一格一模型；静的那一趟自己答自己那两格。"""

    @classmethod
    def setUpClass(cls):
        cls.quiet = quiet_run()

    def test_every_model_answers_with_its_own_cell(self):
        """一：一格一模型，而且命中格与整批那一格对得上。"""
        problems = shape_problems(self.quiet, "the quiet run", answered_in_full=True)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.quiet["stdout"]))
        print("[T324] A: hits %r, lost %r, batch hits %r"
              % (rows_of(self.quiet["document"], HITS_CELL, "quiet"),
                 rows_of(self.quiet["document"], LOST_CELL, "quiet"),
                 self.quiet["document"].get("cache_hits")))

    def test_the_quiet_beat_hits_and_nothing_is_lost(self):
        """二（上半）：没有编辑的那一趟命中在、失效为 0。"""
        problems = quiet_problems(self.quiet, "the quiet run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.quiet["stdout"]))
        print("[T324] B: quiet hits %r, invalidations %r, cache_hits=%r cache_misses=%r"
              % (rows_of(self.quiet["document"], HITS_CELL, "quiet"),
                 rows_of(self.quiet["document"], LOST_CELL, "quiet"),
                 self.quiet["document"].get("cache_hits"), self.quiet["document"].get("cache_misses")))

if __name__ == "__main__":
    unittest.main(verbosity=2)
