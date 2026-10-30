#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03 的摘要那一笔账：摘要自己蒙的那一遍进蒙皮计数。

同一份两模型工程（产品自己存出来的那一份：tests/two_model_project_support.py）走两趟产品自己的 timeline_dump：
第一趟只 scrub 到第 5 帧，第二趟同一条 scrub 再点名第 5 帧的内容摘要（--digest 5）。两趟之间唯一的差别就是
"摘要算了一次"，于是每一份模型那一格蒙皮次数涨的那一格，就是摘要自己蒙的那一遍。

四条判据：

一、两格都在：两趟的 model_usage 都有这一份工程的每一份模型各一行，每行都有 skins 这一格；第二趟真的点名了
   一帧摘要（digests_computed 涨 1，named_digests 里有那一帧），否则下面那一条是拿两份一样的读数比。
二、同一帧：摘要蒙了一遍就记一遍 —— 每一份模型的 skins 各涨 1，合计涨模型数那么多；涨的不是整批一格。
三、反证两臂：
   a) 产品级注入 $MMDM_SUMMARY_SKINS_STAY_UNCOUNTED=1（把这一票的改动退回去：摘要的蒙皮不进计数）：第二条
      必红并点名模型；同一份判据在不注入时是绿的；注入前后那一帧的摘要逐字相同（值一个字节都没动）。
   b) 把一份好读数里模型 0 那一格改大（改答案里的值）：第二条必红。
四、反证的那一行在产品自报里：注入时那一趟的 log 里有一行 [WARN] ... TEST INJECTION ...

期望值从哪来：模型数由报告自己那一段（instances）回答；"摘要真的算了一次"由产品自己的 digests_computed 与
named_digests 回答；"涨了几格"是 1，因为一次内容摘要对每一份模型蒙一遍。

判不了什么

- 不判装配那一侧自己的蒙皮计数（appearance 的 skin_count / skin_count_by_model）：它数的是这一拍写了几个
  实例的顶点流，与这里这一格是两个读者；"装配与摘要共用一份蒙皮结果"是票 14，那时这一格会停在 1。
- 不判蒙了几次顶点：skinned_vertices 与 skins 一起涨，本模块只判 skins 那一格。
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
#: 反证：把这一票的改动退回去（摘要的蒙皮不进蒙皮计数）。
UNCOUNTED_INJECTION = "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_CACHE_COUNTS_FROM_THE_BATCH",
              UNCOUNTED_INJECTION)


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


def a_run(label, digest=False, injection=False):
    report = work(label + ".timeline.json")
    argv = ["timeline_dump", "--project-load", the_two_model_project(), "--scrub", str(FRAME), "--output", report]
    if digest:
        argv += ["--digest", str(FRAME)]
    env = {UNCOUNTED_INJECTION: "1"} if injection else {}
    proc = run_cli(*argv, env_extra=env)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, proc.stdout, proc.stderr))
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
            raise AssertionError("%s: model_usage[%d] carries no whole number in 'skins' (it reads %r)"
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


def premise_problems(plain, summarised, where):
    """一：行都在，而且第二趟真的点名了一帧摘要（否则下面比的是两份一样的读数）。"""
    problems = []
    models = len(rows_of(plain["document"], where + " without the digest"))
    if len(rows_of(summarised["document"], where + " with the digest")) != models:
        problems.append("%s: the two runs carry a different number of model_usage rows, so they are not the same"
                        " project" % where)
    grew = summarised["document"].get("digests_computed", 0) - plain["document"].get("digests_computed", 0)
    if grew != 1:
        problems.append("%s: naming one frame's content digest moved digests_computed by %d, expected 1: this arm"
                        " would compare two readings that both computed no summary" % (where, grew))
    return problems


def growth_problems(plain, summarised, where):
    """二：每一份模型的 skins 各涨 1。"""
    problems = []
    before = skins_of(plain["document"], where + " without the digest")
    after = skins_of(summarised["document"], where + " with the digest")
    totals_before = (plain["document"].get("model_usage_totals") or {}).get("skins")
    totals_after = (summarised["document"].get("model_usage_totals") or {}).get("skins")
    if len(before) != len(after):
        return ["%s: the two runs carry %d and %d model row(s)" % (where, len(before), len(after))]
    for index, (was, now) in enumerate(zip(before, after)):
        if now - was != 1:
            problems.append("%s: model %d's skin count went %d -> %d when one frame's content digest was named:"
                            " the summary skins that model once, and that skin belongs in the same count"
                            % (where, index, was, now))
    if isinstance(totals_before, int) and isinstance(totals_after, int):
        if totals_after - totals_before != len(before):
            problems.append("%s: the batch skin count went %r -> %r for %d model(s): the summary's skins are the"
                            " per-model rows' and the batch number is their sum"
                            % (where, totals_before, totals_after, len(before)))
    return problems


_RUNS = {}


def plain_run():
    if "plain" not in _RUNS:
        _RUNS["plain"] = a_run("scrub-only")
    return _RUNS["plain"]


def digest_run(injection=False):
    key = "digest-injected" if injection else "digest"
    if key not in _RUNS:
        _RUNS[key] = a_run(key, digest=True, injection=injection)
    return _RUNS[key]


class TheSummarySkinIsCountedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plain = plain_run()
        cls.summarised = digest_run()

    def test_the_summary_skin_shows_up_in_the_per_model_rows(self):
        """一、二：同一帧点名一次摘要，每一份模型的蒙皮次数各涨 1。"""
        where = "this run"
        problems = premise_problems(self.plain, self.summarised, where)
        problems += growth_problems(self.plain, self.summarised, where)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T325] A: skins %r -> %r when frame %d's digest was named; digest %s"
              % (skins_of(self.plain["document"], "without the digest"),
                 skins_of(self.summarised["document"], "with the digest"), FRAME,
                 the_frame_digest(self.summarised["document"], "this run")))


class TheUncountedSummaryGoesRedTest(unittest.TestCase):
    """三、四：反证两臂。"""

    def test_the_injection_that_leaves_the_count_alone_is_red(self):
        control = digest_run()
        injected = digest_run(injection=True)
        self.assertEqual(growth_problems(plain_run(), control, "the good run"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = growth_problems(plain_run(), injected, "the injected run")
        self.assertTrue(red, "a summary that skins every model and leaves the skin count where it was is still"
                             " judged as counted")
        self.assertIn("model 0", " ".join(red))
        #   注入只改这一格：那一帧的摘要逐字相同（值一个字节都没动）。
        self.assertEqual(the_frame_digest(control["document"], "the good run"),
                         the_frame_digest(injected["document"], "the injected run"),
                         "the injection moved the frame's digest: it is only allowed to leave the count alone")
        self.assertTrue(any(UNCOUNTED_INJECTION in line and "TEST INJECTION" in line
                            for line in injected["document"].get("log") or []),
                        "the injected run names no [WARN] line about the injection it ran under: %r"
                        % ((injected["document"].get("log") or [])[-4:],))
        print("[T325] B: injected skins %r vs %r -> %s"
              % (skins_of(plain_run()["document"], "plain"),
                 skins_of(injected["document"], "injected"), red[0][:220]))

    def test_a_doctored_skin_count_of_model_0_is_red(self):
        good = digest_run()
        doctored = json.loads(json.dumps(good["document"]))
        doctored["model_usage"][0]["skins"] += 1
        red = growth_problems(plain_run(), {"document": doctored}, "a doctored reading")
        self.assertTrue(red, "a reading that says model 0 was skinned twice by one summary is still judged as"
                             " fine")
        self.assertIn("model 0", " ".join(red))
        print("[T325] C: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
