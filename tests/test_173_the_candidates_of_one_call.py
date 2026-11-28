#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次调用问一组候选姿态：十八个候选各答三个数，其中一个单独传一次答的是同一批数；同一组倒过来传，每个候选的
数一个都不变；骨名不在这副骨架里就具名拒绝，名字说得出第几个候选、哪根骨。

样机只有一份：裙腿第 12 帧绕着腿那根骨转。零点由空候选给出（票 04 的那三个数），而"角度为 0 的一条 turn"与
"空的一组"都必须读到同一个零点——它们是同一次调用的另外两种写法，不是另外两个答案。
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

TMP = tmp_root.tmp_dir("t173-the-candidates-of-one-call")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MARK = "[T173] "
TIERS = ("hard_to_hard", "hard_to_soft", "soft_to_soft")
NUMBERS = ("vertices", "deepest", "depth_squared_sum")
#: 绕着转的那根骨与转的十八个角度（弧度，资产自己的骨名）：同一次调用里的一组候选。
TURNED = "\u5de6\u8db3"
ANGLES = [round(-0.34 + 0.04 * at, 4) for at in range(18)]
#: 单独再传一次的那一个，与那份样机的零点：票 04 读出来的那一帧。
ALONE = 7
ZERO_TIER = {"vertices": 4, "deepest": 0.75, "depth_squared_sum": 2.25}
ZERO_WORST = {"vertex": 4, "depth": 0.75}
#: 拒绝里要认出的那根骨：这个模型没有它（脚本拼错名字、或拿了另一份模型的骨名，都是这一种）。
MISSPELT = "bone.nope"
MISSPELT_AT = 2

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK, TURNED, ANGLES, ALONE, MISSPELT, MISSPELT_AT = (
    sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], json.loads(sys.argv[5]), int(sys.argv[6]), sys.argv[7],
    int(sys.argv[8]))


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "text": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_group(angle):
    return [[TURNED, 0.0, 1.0, 0.0, angle]]


report = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_start_frame", frame=0)
call("set_preview", name="export")
eighteen = [a_group(angle) for angle in ANGLES]
report["eighteen"] = call("try_poses", frame=12, candidates=eighteen)
report["alone"] = call("try_poses", frame=12, candidates=[eighteen[ALONE]])
report["backwards"] = call("try_poses", frame=12, candidates=list(reversed(eighteen)))
report["zero"] = call("try_poses", frame=12, candidates=[])
report["zero_turn"] = call("try_poses", frame=12, candidates=[a_group(0.0)])
report["empty_group"] = call("try_poses", frame=12, candidates=[[]])
misspelt = [a_group(0.1), a_group(0.2), [[MISSPELT, 0.0, 1.0, 0.0, 0.3]], a_group(0.4), a_group(0.5)]
report["misspelt"] = call("try_poses", frame=12, candidates=misspelt)
print(MARK + json.dumps(report, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "the_candidates_of_one_call.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    model = os.path.join(ROOT, "assets", "fixtures", "leg-through-skirt.pmx")
    motion = os.path.join(ROOT, "assets", "fixtures", "leg-through-skirt.vmd")
    done = subprocess.run([MMDM, "python", path, "--", model, motion, MARK, TURNED, json.dumps(ANGLES), str(ALONE),
                           MISSPELT, str(MISSPELT_AT)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the reading did not run (rc=%d): %s"
                             % (done.returncode, fold(done.stderr or done.stdout)))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the reading printed no %s line: %s" % (MARK, fold(done.stderr or done.stdout)))
    _RUN["run"] = report
    return _RUN["run"]


def the_answer(report, key):
    held = report.get(key) or {}
    if held.get("ok") is True:
        return {"ok": True, "data": held.get("data") or {}}
    return {"ok": False, "said": str(held.get("error") or held.get("text") or "")}


def the_candidates(report, key):
    return the_answer(report, key)["data"].get("candidates") or []


def reading_of(candidate):
    """一个候选那一格里的两个数面：三档各三个数与最深那一次的归属，键名就是票 04 钉死的那张表。"""
    return {"tiers": candidate.get("tiers"), "worst": candidate.get("worst")}


def shape_problems(candidate):
    problems = []
    tiers = candidate.get("tiers")
    if not isinstance(tiers, dict) or sorted(tiers) != sorted(TIERS):
        return ["三档不是那三档：%r" % (tiers,)]
    for tier in TIERS:
        held = tiers.get(tier)
        if not isinstance(held, dict) or sorted(held) != sorted(NUMBERS):
            problems.append("%s 那一档不是那三个数：%r" % (tier, held))
    worst = candidate.get("worst")
    if worst is not None and (not isinstance(worst, dict)
                              or sorted(worst) != ["a", "b", "depth", "vertex"]):
        problems.append("最深那一次的归属不是那一格：%r" % (worst,))
    return problems


def list_problems(report):
    """一次调用答的是一组：序号是它在列表里的位置，一个候选一面。"""
    problems = []
    for key, count in (("eighteen", len(ANGLES)), ("backwards", len(ANGLES)), ("alone", 1)):
        held = the_answer(report, key)
        if not held["ok"]:
            problems.append("%s 被拒绝了：%s" % (key, fold(held["said"], 400)))
            continue
        candidates = held["data"].get("candidates") or []
        if len(candidates) != count:
            problems.append("%s 答了 %d 个候选，期望 %d" % (key, len(candidates), count))
            continue
        if [one.get("index") for one in candidates] != list(range(count)):
            problems.append("%s 的序号是 %r，期望它在列表里的位置"
                            % (key, [one.get("index") for one in candidates]))
        for candidate in candidates:
            problems += ["%s %s" % (key, one) for one in shape_problems(candidate)]
    return problems


def alone_problems(report):
    held = the_candidates(report, "eighteen")
    alone = the_candidates(report, "alone")
    if len(held) != len(ANGLES) or len(alone) != 1:
        return ["两组候选没有都答出来：%d / %d" % (len(held), len(alone))]
    if reading_of(alone[0]) != reading_of(held[ALONE]):
        return ["第 %d 个候选单独传一次答的是 %r，混在十八个里答的是 %r"
                % (ALONE, reading_of(alone[0]), reading_of(held[ALONE]))]
    return []


def order_problems(report):
    held = the_candidates(report, "eighteen")
    backwards = the_candidates(report, "backwards")
    if len(held) != len(ANGLES) or len(backwards) != len(ANGLES):
        return ["两组候选没有都答出来：%d / %d" % (len(held), len(backwards))]
    problems = []
    for at in range(len(ANGLES)):
        if reading_of(backwards[at]) != reading_of(held[len(ANGLES) - 1 - at]):
            problems.append("倒过来之后第 %d 个候选（角度 %r）读到 %r，正着传的同一个候选读到 %r"
                            % (at, ANGLES[at], reading_of(backwards[at]), reading_of(held[len(ANGLES) - 1 - at])))
    return problems


def zero_problems(report):
    """空候选、角度为 0 的一条 turn、空的一组：三次调用答的是同一个零点，而那个零点就是这一帧自己的报告。"""
    problems = []
    answers = {}
    for key in ("zero", "zero_turn", "empty_group"):
        held = the_answer(report, key)
        if not held["ok"]:
            problems.append("%s 被拒绝了：%s" % (key, fold(held["said"], 400)))
            continue
        candidates = held["data"].get("candidates") or []
        if len(candidates) != 1:
            problems.append("%s 答了 %d 个候选：一个不做的调用只答帧自己" % (key, len(candidates)))
            continue
        answers[key] = reading_of(candidates[0])
    if len(answers) == 3 and len({json.dumps(one, sort_keys=True) for one in answers.values()}) != 1:
        problems.append("三种空写法答的不是同一个零点：%r" % (answers,))
    for key in sorted(answers):
        tiers = answers[key]["tiers"] or {}
        hard = tiers.get("hard_to_hard") or {}
        if {name: hard.get(name) for name in NUMBERS} != ZERO_TIER:
            problems.append("%s 的硬对硬是 %r，期望 %r" % (key, hard, ZERO_TIER))
        worst = answers[key]["worst"] or {}
        if (worst.get("vertex"), worst.get("depth")) != (ZERO_WORST["vertex"], ZERO_WORST["depth"]):
            problems.append("%s 的最深那一次是 %r，期望 %r" % (key, worst, ZERO_WORST))
        for tier in TIERS[1:]:
            held = tiers.get(tier) or {}
            if held.get("vertices") not in (0, None):
                problems.append("%s 的 %s 读到 %r：这一帧只有硬对硬" % (key, tier, held))
    return problems


def reach_problems(report):
    """十八个候选不是同一个答案：角度真的动到了模型。一个都不变的读数说明那几条 turn 没落下去。"""
    held = the_candidates(report, "eighteen")
    if len(held) != len(ANGLES):
        return ["十八个候选没有都答出来：%d" % (len(held),)]
    written = {json.dumps(reading_of(one), sort_keys=True) for one in held}
    if len(written) < 2:
        return ["十八个角度答的是同一个读数：那几条 turn 没有落到骨上"]
    zero = (reading_of(the_candidates(report, "zero")[0]) if the_candidates(report, "zero") else None)
    if zero is not None and json.dumps(zero, sort_keys=True) not in written and len(written) < 3:
        return ["十八个候选与零点一共只有两种读数：角度只挪动了一个候选"]
    return []


def refusal_problems(report):
    held = the_answer(report, "misspelt")
    if held["ok"]:
        return ["一个不在这副骨架里的骨名被答成了 %r" % (held["data"],)]
    said = held["said"]
    problems = []
    for word in ("candidate %d" % (MISSPELT_AT,), MISSPELT):
        if word not in said:
            problems.append("拒绝里没有 %r：%s" % (word, fold(said, 300)))
    return problems


def all_problems(report):
    return (list_problems(report) + alone_problems(report) + order_problems(report) + zero_problems(report)
            + reach_problems(report) + refusal_problems(report))


def doctored(changes):
    report = json.loads(json.dumps(the_run()))
    changes(report)
    return report


class TheCandidatesOfOneCallTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.report = the_run()

    def test_eighteen_candidates_are_answered_one_by_one(self):
        problems = list_problems(self.report) + reach_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        for candidate in the_candidates(self.report, "eighteen"):
            hard = (candidate.get("tiers") or {}).get("hard_to_hard") or {}
            print("[T173] candidate %d (angle %r): %r worst=%r"
                  % (candidate.get("index"), ANGLES[candidate.get("index")],
                     {name: hard.get(name) for name in NUMBERS}, candidate.get("worst")))

    def test_one_of_them_alone_answers_the_same_numbers(self):
        problems = alone_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T173] alone %d: %s" % (ALONE, json.dumps(reading_of(the_candidates(self.report, "alone")[0]),
                                                         ensure_ascii=False, sort_keys=True)))

    def test_the_order_of_the_list_does_not_move_a_number(self):
        problems = order_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T173] backwards: %d candidates, the same numbers on the same angles" % (len(ANGLES),))

    def test_the_empty_candidate_set_is_the_zero_point_of_the_frame(self):
        problems = zero_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T173] zero: %s" % json.dumps(reading_of(the_candidates(self.report, "zero")[0]),
                                             ensure_ascii=False, sort_keys=True))

    def test_a_bone_the_skeleton_does_not_carry_is_named(self):
        problems = refusal_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T173] refused: %s" % fold(the_answer(self.report, "misspelt")["said"], 300))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """只改这一侧手里的读数：判据要拦的那几件事各红一次。"""

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control run is not green")

    def test_two_candidates_reading_one_answer_is_red(self):
        def swapped(report):
            candidates = report["eighteen"]["data"]["candidates"]
            candidates[0], candidates[1] = candidates[1], candidates[0]

        problems = alone_problems(doctored(swapped)) + order_problems(doctored(swapped))
        self.assertTrue(problems, "两个候选换了答案被当成了一组独立的答案")
        print("[T173] counter-proof (two candidates swapped): %s" % problems[0][:220])

    def test_a_candidate_list_that_answers_one_reading_is_red(self):
        def flattened(report):
            candidates = report["eighteen"]["data"]["candidates"]
            for at in range(1, len(candidates)):
                candidates[at]["tiers"] = json.loads(json.dumps(candidates[0]["tiers"]))
                candidates[at]["worst"] = candidates[0]["worst"]

        problems = reach_problems(doctored(flattened))
        self.assertTrue(problems, "十八个候选答同一个读数被接受了：那几条 turn 没有落到骨上")
        print("[T173] counter-proof (every candidate one reading): %s" % problems[0][:220])

    def test_a_zero_point_that_moved_is_red(self):
        def moved(report):
            report["zero_turn"]["data"]["candidates"][0]["tiers"]["hard_to_hard"]["deepest"] = 0.5

        problems = zero_problems(doctored(moved))
        self.assertTrue(problems, "角度为 0 的一条 turn 挪动了零点")
        print("[T173] counter-proof (a moved zero point): %s" % problems[0][:220])

    def test_a_refusal_that_names_no_candidate_is_red(self):
        def quiet(report):
            report["misspelt"] = {"ok": False, "data": None, "text": "it failed"}

        problems = refusal_problems(doctored(quiet))
        self.assertTrue(problems, "一句点不出第几个候选、哪根骨的失败被当成了具名拒绝")
        self.assertIn("candidate %d" % (MISSPELT_AT,), " ".join(problems))
        print("[T173] counter-proof (a nameless refusal): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
