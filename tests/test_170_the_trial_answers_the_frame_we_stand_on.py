#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""试算答的是会话站着那一帧的真实报告：三档各三个数、最深那一次落在哪、两个部位的组数，以及三条具名拒绝。"""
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

TMP = tmp_root.tmp_dir("t170-the-trial-answers-the-frame-we-stand-on")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "leg-through-skirt.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "leg-through-skirt.vmd")
MARK = "[T170] "
TIERS = ("hard_to_hard", "hard_to_soft", "soft_to_soft")
#: 这一帧腿面被键抬到 z = 1.00，而静置姿态下同一对已经有 0.25：答的是减过基线的那一个数。
DEEPEST = 0.75

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK = sys.argv[1], sys.argv[2], sys.argv[3]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "text": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


report = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_start_frame", frame=0)
call("set_preview", name="export")
for frame in (0, 12, 24):
    call("set_frame", frame=frame)
    report["frame_%d" % frame] = call("try_poses", frame=frame)
call("set_frame", frame=12)
report["refused_frame"] = call("try_poses", frame=13)
report["refused_candidates"] = call("try_poses", frame=12,
                                    candidates=[[["bone.leg", 0.0, 0.0, 1.0, 12.0]]])
call("set_preview", name="real-time")
report["refused_preview"] = call("try_poses", frame=12)
call("set_preview", name="export")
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
    path = os.path.join(TMP, "the-trial-at-three-frames.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", path, "--", MODEL, MOTION, MARK], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold(done.stderr or done.stdout)))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s" % fold(done.stderr or done.stdout))
    table = subprocess.run([MMDM, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    if table.returncode != 0:
        raise AssertionError("%s --api-json did not run (rc=%d): %s"
                             % (MMDM, table.returncode, fold(table.stderr or table.stdout)))
    _RUN["run"] = {"report": report, "table": json.loads(table.stdout)}
    return _RUN["run"]


def the_answer(report, key):
    """一次调用的答案，或它拒绝时的那句话：判据两条路都要读，所以有一处读法。"""
    held = report.get(key) or {}
    if held.get("ok") is True:
        return {"ok": True, "data": held.get("data") or {}}
    return {"ok": False, "said": str(held.get("error") or held.get("text") or "")}


def the_candidate(data):
    """一个候选那一格：这一票的答案只有一个，而三个数住在它里面、不在答案的顶层。"""
    return (data.get("candidates") or [{}])[0]


def the_tier(candidate, tier):
    return (candidate.get("tiers") or {}).get(tier) or {}


def numbers_of(tier):
    return (tier.get("vertices"), tier.get("deepest"), tier.get("depth_squared_sum"))


def answer_problems(report):
    problems = []
    still = the_answer(report, "frame_12")
    if not still["ok"]:
        return ["第 12 帧被拒绝了: %s" % fold(still["said"], 400)]
    data = still["data"]
    if data.get("model", "")[:1] != "#":
        problems.append("答案里的 model 不是读数写下的身份（#3）：%r" % (data.get("model"),))
    if data.get("frame") != 12:
        problems.append("答案报的帧是 %r，答的却是第 12 帧" % (data.get("frame"),))
    candidate = the_candidate(data)
    if numbers_of(the_tier(candidate, "hard_to_hard")) != (4, DEEPEST, 2.25):
        problems.append("第 12 帧硬对硬读到 %r，期望 (4, %r, 2.25)：这是减过静置基线的那个数"
                        % (numbers_of(the_tier(candidate, "hard_to_hard")), DEEPEST))
    for tier in ("hard_to_soft", "soft_to_soft"):
        if numbers_of(the_tier(candidate, tier)) != (0, 0.0, 0.0):
            problems.append("第 12 帧 %s 读到 %r，这一对只有硬的" % (tier, numbers_of(the_tier(candidate, tier))))
    worst = candidate.get("worst")
    if not isinstance(worst, dict):
        problems.append("第 12 帧有穿透却报了 worst=%r" % (worst,))
    else:
        if worst.get("vertex") != 4:
            problems.append("worst 指向顶点 %r，四个角里最小的是 4" % (worst.get("vertex"),))
        if worst.get("depth") != DEEPEST:
            problems.append("worst 的深度是 %r，期望 %r" % (worst.get("depth"), DEEPEST))
        if not (worst.get("a") and worst.get("b")) or worst.get("a") == worst.get("b"):
            problems.append("worst 的两个部位是 %r 与 %r：穿透两头必须是两个不同的部位"
                            % (worst.get("a"), worst.get("b")))
    parts = data.get("parts") or {}
    if (parts.get("bone_groups"), parts.get("vertex_groups")) != (4, 2):
        problems.append("部位组数是 %r，期望三个枠加一个 unframed、两个材质"
                        % ((parts.get("bone_groups"), parts.get("vertex_groups")),))
    for frame in (0, 24):
        resting = the_answer(report, "frame_%d" % frame)
        if not resting["ok"]:
            problems.append("第 %d 帧被拒绝了: %s" % (frame, fold(resting["said"], 400)))
            continue
        resting_candidate = the_candidate(resting["data"])
        for tier in TIERS:
            if numbers_of(the_tier(resting_candidate, tier)) != (0, 0.0, 0.0):
                problems.append("第 %d 帧 %s 读到 %r：静置姿态下同一对本来就有 0.25，扣掉之后必须是零"
                                % (frame, tier, numbers_of(the_tier(resting_candidate, tier))))
        if resting_candidate.get("worst") is not None:
            problems.append("第 %d 帧没有穿透，worst 却是 %r" % (frame, resting_candidate.get("worst")))
    return problems


#: 三条具名拒绝各判一次：它拒绝了，而且那句话里点得出是哪一条（参数名与那两个预览的名字是契约，不是散文）。
REFUSALS = {
    "refused_frame": ("--frame", ("12", "13")),
    "refused_candidates": ("--candidates", ()),
    "refused_preview": ("preview", ("real-time",)),
}


def refusal_problems(report):
    problems = []
    for key, (names, also) in sorted(REFUSALS.items()):
        held = the_answer(report, key)
        if held["ok"]:
            problems.append("%s 这一次没有被拒绝，答案是 %r" % (key, held["data"]))
            continue
        said = held["said"]
        if names not in said:
            problems.append("%s 的拒绝里点不出是哪一条（没有 %r）：%s" % (key, names, fold(said, 300)))
        for word in also:
            if word not in said:
                problems.append("%s 的拒绝里没有 %r：%s" % (key, word, fold(said, 300)))
    return problems


def table_problems(table):
    problems = []
    found = [one for one in table.get("operators") or [] if one.get("name") == "try_poses"]
    if len(found) != 1:
        return ["算子表里 try_poses 有 %d 条" % (len(found),)]
    entry = found[0]
    if entry.get("visible") is not True:
        problems.append("try_poses 不在对外承诺里（visible=%r）" % (entry.get("visible"),))
    params = {one.get("name"): one for one in entry.get("params") or []}
    if set(params) != {"frame", "model", "candidates"}:
        problems.append("try_poses 的参数是 %r" % (sorted(params),))
    else:
        if params["candidates"].get("type") != "turn groups":
            problems.append("candidates 的类型是 %r" % (params["candidates"].get("type"),))
        if params["frame"].get("required") is not True:
            problems.append("frame 不是必填的（required=%r）" % (params["frame"].get("required"),))
        if params["candidates"].get("values"):
            problems.append("candidates 声明了闭集 %r：一条 turn 的写法住在它的说明里"
                            % (params["candidates"].get("values"),))
    return problems


def all_problems(run):
    return answer_problems(run["report"]) + refusal_problems(run["report"]) + table_problems(run["table"])


def doctored(changes):
    run = json.loads(json.dumps(the_run()))
    changes(run)
    return run


class TheTrialAnswersTheFrameWeStandOnTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_the_still_frame_reads_the_depth_less_the_rest_pose(self):
        problems = answer_problems(self.reading["report"])
        self.assertEqual(problems, [], "\n".join(problems))
        data = the_answer(self.reading["report"], "frame_12")["data"]
        candidate = the_candidate(data)
        print("[T170] frame 12: %r worst=%r parts=%r"
              % ({tier: numbers_of(the_tier(candidate, tier)) for tier in TIERS},
                 candidate.get("worst"), data.get("parts")))

    def test_each_of_the_three_refusals_names_itself(self):
        problems = refusal_problems(self.reading["report"])
        self.assertEqual(problems, [], "\n".join(problems))
        for key in sorted(REFUSALS):
            print("[T170] %s: %s" % (key, fold(the_answer(self.reading["report"], key)["said"], 200)))

    def test_the_table_promises_the_trial_and_its_turn_groups(self):
        problems = table_problems(self.reading["table"])
        self.assertEqual(problems, [], "\n".join(problems))
        entry = [one for one in self.reading["table"]["operators"] if one["name"] == "try_poses"][0]
        print("[T170] table: visible=%r params=%r"
              % (entry["visible"], [(one["name"], one["type"]) for one in entry["params"]]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """只改这一侧手里的读数：判据要拦的那几件事各红一次。"""

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control run is not green")

    def test_a_depth_that_did_not_take_the_baseline_off_is_red(self):
        def without_the_baseline(run):
            tier = run["report"]["frame_12"]["data"]["candidates"][0]["tiers"]["hard_to_hard"]
            tier["deepest"] = 1.0
            tier["depth_squared_sum"] = 4.0

        problems = answer_problems(doctored(without_the_baseline)["report"])
        self.assertTrue(problems, "扣基线之前的几何量（1.00）被当成了答案")
        self.assertIn("硬对硬", " ".join(problems))
        print("[T170] counter-proof (no baseline): %s" % problems[0][:220])

    def test_a_rest_pose_that_crosses_is_red(self):
        def resting_crosses(run):
            run["report"]["frame_0"]["data"]["candidates"][0]["tiers"]["hard_to_hard"]["vertices"] = 4

        problems = answer_problems(doctored(resting_crosses)["report"])
        self.assertTrue(problems, "静置姿态自己的 0.25 被算成了穿透")
        self.assertIn("第 0 帧", " ".join(problems))
        print("[T170] counter-proof (a rest pose crossing): %s" % problems[0][:220])

    def test_a_trial_that_is_not_promised_is_red(self):
        def hidden(run):
            [one for one in run["table"]["operators"] if one["name"] == "try_poses"][0]["visible"] = False

        problems = table_problems(doctored(hidden)["table"])
        self.assertTrue(problems, "藏在内部条目里的 try_poses 被当成了承诺")
        self.assertIn("visible", " ".join(problems))
        print("[T170] counter-proof (not visible): %s" % problems[0][:220])

    def test_a_refusal_that_says_nothing_is_red(self):
        def quiet(run):
            run["report"]["refused_candidates"] = {"ok": False, "data": None, "text": "it failed"}

        problems = refusal_problems(doctored(quiet)["report"])
        self.assertTrue(problems, "一句点不出是哪一条的失败被当成了具名拒绝")
        self.assertIn("--candidates", " ".join(problems))
        print("[T170] counter-proof (a nameless refusal): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
