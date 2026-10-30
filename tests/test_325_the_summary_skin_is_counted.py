#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的摘要那一笔账，票 14 改形：一份蒙皮只做一次，两个读者共用。

同一份两模型工程（产品自己存出来的那一份：tests/two_model_project_support.py）走三趟产品自己的 timeline_dump：
第一趟只 scrub 到第 5 帧；第二趟同一条 scrub 再点名第 5 帧的内容摘要（--digest 5）；第三趟把第 5 帧站两次、两次
都点名它的摘要。三趟之间唯一的差别就是"这一帧被几个读者点名"。

三条判据：

一、第一个读者付一次：摘要对每一份模型蒙一遍，于是每一份模型的 skins 各涨 1、合计涨模型数那么多（这一格不是
   整批一个数）。
二、第二个读者不再付：同一帧再点名一次，每一份模型的 skins 一个也不涨，两趟交出来的那一帧摘要逐字相同 ——
   摘要读的是求值器留下的那一份蒙皮，不是它自己又蒙的一遍。
三、反证（改答案里的值）：把第二趟里模型 0 那一格改大，第二条必红并点名 model 0。

改形的理由（原来判什么 / 改成判什么 / 为什么不是弱化）

原来判什么：点名一帧的摘要，每一份模型的 skins 各涨 1（摘要自己蒙的那一遍进计数）；反证是产品级注入
$MMDM_SUMMARY_SKINS_STAY_UNCOUNTED=1 让那一格不涨（那一个注入已随票 14 删掉，现在的反证在下一段）。

改成判什么：第一个读者仍然各涨 1（第一条，一字未动），而同一帧的第二个读者涨 0（第二条）。原来的产品级
反证 $MMDM_SKIN_SERIAL_FROZEN=1（见 test_362）随产品里那条分支一起删了（票 02/04），于是第一条与第二条
今天只剩正控；从外面伪造不出"冻住的蒙皮号"。

为什么不是弱化：第一条的读数与断言都在；第二条是原来没有的臂 —— 旧口径判的是"摘要自己那一遍被记下来了"，
它数不出"两遍"（那正是票 03 记下来的现场：同一帧先要装配、再要摘要，逐模型 skins 是 2），新口径判的是
"同一份蒙皮只付一次钱"，而且它比旧口径多一个反方向：读者多了，数不涨。旧的那一支注入随着摘要自己那一遍
一起消失（摘要不再有自己的一遍可藏），换成的那一支同时把这两条都判红。

期望值从哪来：模型数由报告自己那一段（model_usage 的行数）回答；"摘要真的算了一次"由产品自己的
digests_computed 与 named_digests 回答；"涨了几格"是 1，因为一次内容摘要对每一份模型蒙一遍（第一次）。

判不了什么

- 不判装配那一侧自己的蒙皮计数（appearance 的 skin_count / skin_count_by_model）：它数的是这一拍写了几个实例
  的顶点流，与这里这一格是两个读者。今天装配根本不在 cpu 上蒙皮，所以"同一帧先要装配、再要摘要"这个现场本仓
  造不出来；"两个读者共用一份"由本模块的第二条（同一帧点名两次）与 test_361 判。
- 不判蒙了几次顶点：skinned_vertices 与 skins 一起涨，本模块只判 skins 那一格。
- 不判跨帧共享：那是帧缓存条目的事（spec 实施决定五），本批不做。
- 不判墙钟。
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

TMP = tmp_root.tmp_dir("t325-summary-skin-counted")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
FRAME = 5
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_CACHE_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_FK_FROZEN", "MMDM_REPUBLISH_EVERY_MODEL", "MMDM_SKIN_SERIAL_FROZEN")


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
    if _PROJECT:
        return _PROJECT["path"]
    sandbox = os.path.join(TMP, "setup")
    _PROJECT["path"] = two_instance_project(os.path.join(sandbox, "two-instances.project.json"), CLI,
                                            os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), sandbox)
    return _PROJECT["path"]


def a_run(label, scrub, digest):
    report = work(label + ".timeline.json")
    argv = ["timeline_dump", "--project-load", the_two_model_project(), "--scrub", scrub]
    if digest:
        argv += ["--digest", digest]
    argv += ["--output", report]
    proc = run_cli(*argv)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}


def rows_of(document, where):
    rows = document.get("model_usage")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no model_usage rows (it reads %r): the per-model skin count"
                             " cannot be read at all" % (where, rows))
    return rows


def skins_of(document, where):
    numbers = []
    for index, row in enumerate(rows_of(document, where)):
        value = row.get("skins")
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: model_usage[%d] carries no whole number in skins (it reads %r)"
                                 % (where, index, row))
        numbers.append(value)
    return numbers


def the_frame_digest(document, where):
    named = document.get("named_digests") or {}
    value = named.get(str(FRAME))
    if not isinstance(value, str) or len(value) != 64:
        raise AssertionError("%s: the run named no content digest for frame %d (named_digests reads %r)"
                             % (where, FRAME, named))
    return value


def computed_of(document):
    value = document.get("digests_computed")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def premise_problems(plain, once, where):
    """一的前提：行都在，而且第二趟真的点名了一帧摘要。"""
    problems = []
    models = len(rows_of(plain["document"], where + " without the digest"))
    if len(rows_of(once["document"], where + " with the digest")) != models:
        problems.append("%s: the two runs carry a different number of model_usage rows, so they are not the same"
                        " project" % where)
    grew = computed_of(once["document"]) - computed_of(plain["document"])
    if grew != 1:
        problems.append("%s: naming one frame's content digest moved digests_computed by %d, expected 1: this arm"
                        " would compare two readings that both computed no summary" % (where, grew))
    return problems


def first_reader_problems(plain, once, where):
    """一：每一份模型的 skins 各涨 1。"""
    problems = premise_problems(plain, once, where)
    before = skins_of(plain["document"], where + " without the digest")
    after = skins_of(once["document"], where + " with the digest")
    totals_before = (plain["document"].get("model_usage_totals") or {}).get("skins")
    totals_after = (once["document"].get("model_usage_totals") or {}).get("skins")
    if len(before) != len(after):
        return problems + ["%s: the two runs carry %d and %d model row(s)" % (where, len(before), len(after))]
    for index, (was, now) in enumerate(zip(before, after)):
        if now - was != 1:
            problems.append("%s: model %d's skin count went %d -> %d when one frame's content digest was named:"
                            " the summary skins that model once, and that skin belongs in the same count"
                            % (where, index, was, now))
    if isinstance(totals_before, int) and isinstance(totals_after, int):
        if totals_after - totals_before != len(before):
            problems.append("%s: the batch skin count went %r -> %r for %d model(s): the summary's skin is the"
                            " per-model rows' and the batch number is their sum"
                            % (where, totals_before, totals_after, len(before)))
    return problems


def second_reader_problems(once, twice, where):
    """二：同一帧的第二个读者一个也不涨，那一帧的摘要逐字相同。"""
    problems = []
    first = skins_of(once["document"], where + " with one reader")
    second = skins_of(twice["document"], where + " with two readers")
    if len(first) != len(second):
        return ["%s: the two runs carry %d and %d model row(s)" % (where, len(first), len(second))]
    grew = computed_of(twice["document"]) - computed_of(once["document"])
    if grew != 1:
        problems.append("%s: naming the same frame's digest a second time moved digests_computed by %d, expected 1:"
                        " this arm would compare two readings where the second reader read nothing"
                        % (where, grew))
    for index, (was, now) in enumerate(zip(first, second)):
        if now != was:
            problems.append("%s: model %d's skin count went %d -> %d when the SAME frame's digest was named a"
                            " second time: the second reader of a skin the model already has pays nothing"
                            % (where, index, was, now))
    if the_frame_digest(once["document"], where + " with one reader") != the_frame_digest(
            twice["document"], where + " with two readers"):
        problems.append("%s: frame %d's content digest moved when the second reader read the same skin: sharing a"
                        " skin must not change one byte of it" % (where, FRAME))
    return problems


_RUNS = {}


def plain_run():
    if "plain" not in _RUNS:
        _RUNS["plain"] = a_run("scrub-only", str(FRAME), None)
    return _RUNS["plain"]


def once_run():
    if "once" not in _RUNS:
        _RUNS["once"] = a_run("digest-once", str(FRAME), str(FRAME))
    return _RUNS["once"]


def twice_run():
    if "twice" not in _RUNS:
        _RUNS["twice"] = a_run("digest-twice", "%d,%d" % (FRAME, FRAME), str(FRAME))
    return _RUNS["twice"]


class TheSummarySkinIsCountedOnceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plain = plain_run()
        cls.once = once_run()
        cls.twice = twice_run()

    def test_the_first_reader_pays_once_for_every_model(self):
        """一：点名一次摘要，每一份模型的蒙皮次数各涨 1。"""
        problems = first_reader_problems(self.plain, self.once, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T325] A: skins %r -> %r when frame %d's digest was named; digest %s"
              % (skins_of(self.plain["document"], "without the digest"),
                 skins_of(self.once["document"], "with the digest"), FRAME,
                 the_frame_digest(self.once["document"], "this run")))

    def test_the_second_reader_of_the_same_frame_pays_nothing(self):
        """二：同一帧的第二个读者一个也不涨，摘要逐字相同。"""
        problems = second_reader_problems(self.once, self.twice, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T325] B: one reader %r -> two readers %r, digest %s"
              % (skins_of(self.once["document"], "one reader"),
                 skins_of(self.twice["document"], "two readers"),
                 the_frame_digest(self.twice["document"], "two readers")))


class TheSecondPaymentCanGoRedTest(unittest.TestCase):
    """三、反证（改答案里的值）。"""

    @classmethod
    def setUpClass(cls):
        cls.once = once_run()
        cls.twice = twice_run()

    def test_a_doctored_skin_count_of_model_0_is_red(self):
        good = json.loads(json.dumps(self.twice["document"]))
        doctored = json.loads(json.dumps(self.twice["document"]))
        doctored["model_usage"][0]["skins"] += 1
        self.assertEqual(second_reader_problems(self.once, {"document": good}, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = second_reader_problems(self.once, {"document": doctored}, "a doctored reading")
        self.assertTrue(red, "a reading that says model 0 was skinned twice for one frame's summary is still"
                             " judged as fine")
        self.assertIn("model 0", " ".join(red))
        print("[T325] C: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
