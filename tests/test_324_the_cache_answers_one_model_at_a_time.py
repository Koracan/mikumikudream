#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的帧缓存账：命中与失效按模型各一格。

一份两模型的工程（产品自己存出来的那一份：tests/two_model_project_support.py，帧缓存开着）走两趟产品自己的
timeline_dump：

- 静的那一趟 scrub 0,0：第 0 帧算一次、再命中一次，中间什么都没有编辑；
- 编辑的那一趟 scrub 0,0,5,0：在第 5 帧那一次之后，产品自己往动作里写下一个键（$MMDM_TIMELINE_WRITE_EDIT=5），
  再回到第 0 帧 —— 那一条条目因此答不出来了。写键那道门自己就是一条判据的反证门（test_15 判它必须让那一趟
  变红），所以编辑的这一趟 rc=1 是那道门的事，不是这两格的事：本模块把它钉成"红的理由就是那一条"。

四条判据：

一、那两格在，而且一条模型一格：cache_hits_by_model 与 cache_invalidations_by_model 的长度都等于这一份工程
   的模型数，每一格都是整数；命中格的和不少于整批命中（cache_hits）乘以模型数 —— 整批的每一次命中都是"整条
   条目作答"，它给每一份模型各算一次，只有"这一条只答得出一部分模型"的那几次会让和更大（那一趟必须没有编辑，
   所以它的和恰好等于积）。
二、那两格各自答什么：静的那一趟命中 1,1、失效 0,0；编辑的那一趟命中 1,2、失效 1,0。那一趟在第 5 帧写下的
   键点的是模型 0 的名字，于是条目里模型 0 那一半不再是这一拍的、模型 1 那一半还是 —— 编辑之后回到第 0 帧
   那一次，模型 1 命中、模型 0 失效。两次命中里的一次来自编辑之前那一次整条作答，模型 1 多出的那一次来自
   编辑之后那一次；失效那一次只点名被编辑的那一份模型。
三、反证两臂：
   a) 产品级注入 $MMDM_CACHE_COUNTS_FROM_THE_BATCH=1（两格改报整批的一个数）：第一条必红并点名那一格；同一份
      判据在不注入时是绿的；注入只改这两格，同一趟的每一帧姿态水印与摘要逐字相同（值一个字节都没动）。
   b) 把一份好读数里失效那一格改大（改答案里的值）：第二条必红。
四、编辑那一趟红得有理由：它的 error 点名"WROTE EDIT DATA"，于是这两格读到的是"一次真的写下的编辑"之后的样子，
   不是"某一处悄悄清空了缓存"。

期望值从哪来：模型数由报告自己那一段（instances）回答；"这一趟真的命中过一次"由整批那一格（cache_hits）回答，
不是本模块自己数出来的。

判不了什么

- 不判"条目该不该整条作废"：那是这一条两格之外的判定。这两格只让"哪一份模型的答案没了"读得出来，于是它们
   读的是逐模型的判定本身，不是某一次编辑的代价。
- 不判编辑之后世界重放了多少帧：世界那一路的读数不是这一票的格子。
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
EDITED_SCRUB = "0,0,5,0"
WRITE_EDIT_FRAME = "5"
WRITE_EDIT = "MMDM_TIMELINE_WRITE_EDIT"
#: 反证：两格改报整批的一个数（这一票之前的形状）。
BATCH_INJECTION = "MMDM_CACHE_COUNTS_FROM_THE_BATCH"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH",
              "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED", BATCH_INJECTION)
HITS_CELL = "cache_hits_by_model"
LOST_CELL = "cache_invalidations_by_model"
#: 写键那道门自己的判词：编辑那一趟红在这一句上（不是红在这两格上）。
EDIT_DOOR_TEXT = "WROTE EDIT DATA"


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
    for name in INJECTIONS + (WRITE_EDIT,):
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


def a_run(label, scrub, write_edit=None, injection=False):
    report = work(label + ".timeline.json")
    env = {}
    if write_edit is not None:
        env[WRITE_EDIT] = write_edit
    if injection:
        env[BATCH_INJECTION] = "1"
    proc = run_cli("timeline_dump", "--project-load", the_two_model_project(), "--scrub", scrub,
                   "--output", report, env_extra=env)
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


def edited_run(injection=False):
    key = "edited-injected" if injection else "edited"
    if key not in _RUNS:
        _RUNS[key] = a_run(key, EDITED_SCRUB, write_edit=WRITE_EDIT_FRAME, injection=injection)
    return _RUNS[key]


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


def edited_problems(run, where):
    """二（下半）、四：编辑的那一趟 —— 失效 1,0，而红在写键那道门上。"""
    problems = []
    document = run["document"]
    models = models_of(document, where)
    lost = rows_of(document, LOST_CELL, where)
    hits = rows_of(document, HITS_CELL, where)
    #   那个键写在第 5 帧、点的是模型 0 的名字：条目里模型 0 那一半不是这一拍的了，模型 1 那一半还是。
    expected_lost = [1] + [0] * (models - 1)
    expected_hits = [1, 2] + [1] * (models - 2)
    if len(lost) == models and lost != expected_lost:
        problems.append("%s: the per-model invalidations read %r, expected %r: the key that was written names model 0,"
                        " so model 0's half of the entry the edit moved under is gone and the other models' halves"
                        " still answer" % (where, lost, expected_lost))
    if len(hits) == models and hits != expected_hits:
        problems.append("%s: the per-model hits read %r, expected %r: the one whole answer before the edit counts"
                        " once per model, and the model the edit did not name answers again when the walk comes back"
                        " to the frame" % (where, hits, expected_hits))
    error = document.get("error") or ""
    if EDIT_DOOR_TEXT not in error:
        problems.append("%s: this run writes a key at frame %s and its verdict is %r: the redness it ends with has"
                        " to be that door's, or the two cells above are read off a run that went red for another"
                        " reason" % (where, WRITE_EDIT_FRAME, error[:200]))
    return problems


class TheCacheAccountsOneModelAtATimeTest(unittest.TestCase):
    """一、二、四：一格一模型；静的那一趟与编辑的那一趟各答各的。"""

    @classmethod
    def setUpClass(cls):
        cls.quiet = quiet_run()
        cls.edited = edited_run()

    def test_every_model_answers_with_its_own_cell(self):
        """一：一格一模型，而且命中格与整批那一格对得上。"""
        problems = shape_problems(self.quiet, "the quiet run", answered_in_full=True)
        problems += shape_problems(self.edited, "the edited run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.edited["stdout"]))
        print("[T324] A: hits %r / %r, lost %r / %r, batch hits %r / %r"
              % (rows_of(self.quiet["document"], HITS_CELL, "quiet"),
                 rows_of(self.edited["document"], HITS_CELL, "edited"),
                 rows_of(self.quiet["document"], LOST_CELL, "quiet"),
                 rows_of(self.edited["document"], LOST_CELL, "edited"),
                 self.quiet["document"].get("cache_hits"), self.edited["document"].get("cache_hits")))

    def test_the_quiet_beat_hits_and_nothing_is_lost(self):
        """二（上半）：没有编辑的那一趟命中在、失效为 0。"""
        problems = quiet_problems(self.quiet, "the quiet run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(self.quiet["stdout"]))
        print("[T324] B: quiet hits %r, invalidations %r, cache_hits=%r cache_misses=%r"
              % (rows_of(self.quiet["document"], HITS_CELL, "quiet"),
                 rows_of(self.quiet["document"], LOST_CELL, "quiet"),
                 self.quiet["document"].get("cache_hits"), self.quiet["document"].get("cache_misses")))

    def test_one_edit_loses_the_entry_for_the_model_it_names(self):
        """二（下半）、四：编辑的那一趟只有被点名的那一份失效，而红在那道写键的门上。"""
        problems = edited_problems(self.edited, "the edited run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + fold(self.edited["document"].get("error")))
        print("[T324] C: edited hits %r, invalidations %r, cache_hits=%r cache_misses=%r, verdict: %s"
              % (rows_of(self.edited["document"], HITS_CELL, "edited"),
                 rows_of(self.edited["document"], LOST_CELL, "edited"),
                 self.edited["document"].get("cache_hits"), self.edited["document"].get("cache_misses"),
                 (self.edited["document"].get("error") or "")[:120]))


class TheBatchAccountGoesRedTest(unittest.TestCase):
    """三：反证两臂。"""

    def test_the_injection_that_reports_one_row_is_red(self):
        control = edited_run()
        injected = edited_run(injection=True)
        self.assertEqual(shape_problems(control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = shape_problems(injected, "the injected run")
        self.assertTrue(red, "one row for the whole batch is still read as one cell per model: the per-model"
                            " account is judged by nothing")
        self.assertIn(HITS_CELL, " ".join(red))
        #   注入只改这两格：同一趟的每一帧姿态水印与摘要逐字相同（值一个字节都没动）。
        self.assertEqual([s.get("pose_sha256") for s in control["document"].get("requests") or []],
                         [s.get("pose_sha256") for s in injected["document"].get("requests") or []],
                         "the injection moved a frame's pose watermark: it is only allowed to change the two cells")
        self.assertEqual(control["document"].get("named_digests"), injected["document"].get("named_digests"),
                         "the injection moved a named digest: it is only allowed to change the two cells")
        self.assertTrue(any(BATCH_INJECTION in line and "TEST INJECTION" in line
                            for line in injected["document"].get("log") or []),
                        "the injected run names no [WARN] line about the injection it ran under: %r"
                        % ((injected["document"].get("log") or [])[-4:],))
        print("[T324] D: injected hits %r, invalidations %r -> %s"
              % (injected["document"].get(HITS_CELL), injected["document"].get(LOST_CELL), red[0][:220]))

    def test_a_doctored_cell_is_red(self):
        good = edited_run()
        doctored = json.loads(json.dumps(good))
        doctored["document"][LOST_CELL] = [2] * len(doctored["document"].get(LOST_CELL) or [])
        red = edited_problems(doctored, "a doctored reading")
        self.assertTrue(red, "a reading that says a model lost its answer twice is still judged as fine")
        print("[T324] E: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
