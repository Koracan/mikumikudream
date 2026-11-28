#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""试算答的是会话站着那一帧的真实报告：三档各三个数、最深那一次落在哪一对部位上、部位组数、三条具名拒绝。

三个样机各判一件事：裙腿那一条判「深度减掉静置基线」（第 12 帧 4 个顶点各 0.75），同部位内折那一条判
「同部位不成对」（一个材质两片互穿，任何一帧都是零），跨材质共用顶点那一条判「部位取资产顺序里第一个引用
它的材质」（第 10 帧下标 3 归受け材質、深度 1.00；换成「最后一个」它是共有材质的顶点，读数是零）。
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

TMP = tmp_root.tmp_dir("t170-the-trial-answers-the-frame-we-stand-on")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MARK = "[T170] "
TIERS = ("hard_to_hard", "hard_to_soft", "soft_to_soft")
ZEROS = {"vertices": 0, "deepest": 0.0, "depth_squared_sum": 0.0}
#: 三个样机各自要读的帧。每一份的第一个帧都不是有穿透的那一帧，静置那一帧因此也判得到。
FIXTURES = {
    "leg-through-skirt": (0, 12, 24),
    "fold-within-one-part": (0, 7),
    "shared-corner-across-parts": (0, 10, 20),
    "rest-ik-pull": (0,),
}
#: 每一份样机在打印那一行里读的是哪一帧：有穿透的样机读它中间那一帧，静置的那一份读它的第一帧。
PRINTED_FRAME = {"leg-through-skirt": 12, "fold-within-one-part": 7, "shared-corner-across-parts": 10,
                 "rest-ik-pull": 0}
#: 跨材质共用顶点那一对的归属：资产里两个材质自己的名字（受け = 菱形，共有 = 方片）。规则判的是哪一个持有下标 3，
#: 所以这两个名字是判据的一半：换成「最后一个引用它的材质」时 a 与 b 会反过来、而读数变成零。
SHARED_CORNER_WORST = ("\u53d7\u3051\u6750\u8cea", "\u5171\u6709\u6750\u8cea")

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK, FRAMES = sys.argv[1], sys.argv[2], sys.argv[3], [int(one) for one in sys.argv[4].split(",")]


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
for frame in FRAMES:
    call("set_frame", frame=frame)
    report["frame_%d" % frame] = call("try_poses", frame=frame)
call("set_frame", frame=FRAMES[-1])
# 表覆盖到哪儿由产品自己说：最后一帧一个键落在哪儿是它读出来的，不是这份用例数的。
report["timeline"] = call("timeline")
past_the_table = (report["timeline"].get("data") or {}).get("max_key_frame", FRAMES[-1]) + 1
report["refused_frame"] = call("try_poses", frame=past_the_table)
report["refused_candidates"] = call("try_poses", frame=FRAMES[-1],
                                    candidates=[[["bone.holder", 0.0, 0.0, 1.0, 12.0]]])
call("set_preview", name="real-time")
report["refused_preview"] = call("try_poses", frame=FRAMES[-1])
call("set_preview", name="export")
print(MARK + json.dumps(report, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def one_fixture(name):
    """一个样机的那一次读：开空工程、装模型与动作、按帧问、再问三条拒绝。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, ("the-trial-at-three-frames-" + name + ".py").replace("-", "_"))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    model = os.path.join(ROOT, "assets", "fixtures", name + ".pmx")
    motion = os.path.join(ROOT, "assets", "fixtures", name + ".vmd")
    frames = ",".join(str(one) for one in FIXTURES[name])
    done = subprocess.run([MMDM, "python", path, "--", model, motion, MARK, frames], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("%s did not run (rc=%d): %s"
                             % (name, done.returncode, fold(done.stderr or done.stdout)))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("%s printed no reading line: %s" % (name, fold(done.stderr or done.stdout)))
    return report


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    report = {name: one_fixture(name) for name in sorted(FIXTURES)}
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
    """一个候选那一格：一个空候选集只答一个候选，三个数住在它里面、不在答案的顶层。"""
    return (data.get("candidates") or [{}])[0]


def the_tier(candidate, tier):
    return (candidate.get("tiers") or {}).get(tier) or {}


def numbers_of(tier):
    return (tier.get("vertices"), tier.get("deepest"), tier.get("depth_squared_sum"))


def the_worst(candidate):
    return candidate.get("worst")


def verdict_of(candidate, tier="hard_to_hard"):
    """一个候选在一档上的三个数，写成判据要的那三个键。"""
    held = the_tier(candidate, tier)
    return {"vertices": held.get("vertices"), "deepest": held.get("deepest"),
            "depth_squared_sum": held.get("depth_squared_sum")}


def a_crossing(where, data, tier, want, vertex, depth, parts):
    problems = []
    candidate = the_candidate(data)
    if verdict_of(candidate, tier) != want:
        problems.append("%s %s 读到 %r，期望 %r" % (where, tier, verdict_of(candidate, tier), want))
    for other in TIERS:
        if other == tier:
            continue
        if verdict_of(candidate, other) != ZEROS:
            problems.append("%s %s 读到 %r，这一对只有%s" % (where, other, verdict_of(candidate, other), tier))
    worst = the_worst(candidate)
    if not isinstance(worst, dict):
        problems.append("%s 有穿透却报了 worst=%r" % (where, worst))
        return problems
    if worst.get("vertex") != vertex:
        problems.append("%s worst 指向顶点 %r，期望 %r" % (where, worst.get("vertex"), vertex))
    if worst.get("depth") != depth:
        problems.append("%s worst 的深度是 %r，期望 %r" % (where, worst.get("depth"), depth))
    got = (worst.get("a"), worst.get("b"))
    if parts is not None and got != parts:
        problems.append("%s worst 的两个部位是 %r，期望 %r" % (where, got, parts))
    elif parts is None and (not all(got) or got[0] == got[1]):
        problems.append("%s worst 的两个部位是 %r：穿透两头必须是两个不同的部位" % (where, got))
    return problems


def a_rest_pose(where, data):
    problems = []
    candidate = the_candidate(data)
    for tier in TIERS:
        if verdict_of(candidate, tier) != ZEROS:
            problems.append("%s %s 读到 %r：静置姿态下同一对的深度被减掉了，这里必须是零"
                            % (where, tier, verdict_of(candidate, tier)))
    if the_worst(candidate) is not None:
        problems.append("%s 没有穿透，worst 却是 %r" % (where, the_worst(candidate)))
    return problems


def a_parts_cell(where, data, bone_groups, vertex_groups):
    parts = data.get("parts") or {}
    if (parts.get("bone_groups"), parts.get("vertex_groups")) != (bone_groups, vertex_groups):
        return ["%s 的部位组数是 %r，期望 (%d, %d)"
                % (where, (parts.get("bone_groups"), parts.get("vertex_groups")), bone_groups, vertex_groups)]
    return []


def answer_problems(report):
    problems = []
    for name in sorted(FIXTURES):
        held = the_answer(report[name], "frame_%d" % PRINTED_FRAME[name])
        if not held["ok"]:
            problems.append("%s 被拒绝了: %s" % (name, fold(held["said"], 400)))
            continue
        if held["data"].get("model", "")[:1] != "#":
            problems.append("%s 答案里的 model 不是读数写下的身份（#3）：%r"
                            % (name, held["data"].get("model")))

    leg = the_answer(report["leg-through-skirt"], "frame_12")
    if leg["ok"]:
        problems += a_crossing("裙腿第 12 帧", leg["data"], "hard_to_hard",
                               {"vertices": 4, "deepest": 0.75, "depth_squared_sum": 2.25}, 4, 0.75, None)
        problems += a_parts_cell("裙腿第 12 帧", leg["data"], 4, 2)
    for frame in (0, 24):
        resting = the_answer(report["leg-through-skirt"], "frame_%d" % frame)
        if resting["ok"]:
            problems += a_rest_pose("裙腿第 %d 帧" % frame, resting["data"])

    shared = the_answer(report["shared-corner-across-parts"], "frame_10")
    if shared["ok"]:
        problems += a_crossing("共用顶点第 10 帧", shared["data"], "hard_to_hard",
                               {"vertices": 1, "deepest": 1.0, "depth_squared_sum": 1.0}, 3, 1.0,
                               SHARED_CORNER_WORST)
        problems += a_parts_cell("共用顶点第 10 帧", shared["data"], 1, 2)
    for frame in (0, 20):
        resting = the_answer(report["shared-corner-across-parts"], "frame_%d" % frame)
        if resting["ok"]:
            problems += a_rest_pose("共用顶点第 %d 帧" % frame, resting["data"])

    for frame in FIXTURES["fold-within-one-part"]:
        resting = the_answer(report["fold-within-one-part"], "frame_%d" % frame)
        if resting["ok"]:
            problems += a_rest_pose("同部位内折第 %d 帧" % frame, resting["data"])
            problems += a_parts_cell("同部位内折第 %d 帧" % frame, resting["data"], 1, 1)

    for frame in FIXTURES["rest-ik-pull"]:
        resting = the_answer(report["rest-ik-pull"], "frame_%d" % frame)
        if resting["ok"]:
            problems += a_rest_pose("引擎静置第 %d 帧" % frame, resting["data"])
            problems += a_parts_cell("引擎静置第 %d 帧" % frame, resting["data"], 2, 2)
    return problems


def the_refusals(name, report):
    """三条具名拒绝各判一次：它拒绝了，而且那句话里点得出是哪一条（第几个候选与哪根骨、那一对帧号、那两个预览
    的名字是契约，不是散文）。帧号按这份样机自己读出来的那两个端点算，所以判据不钉一个数字。"""
    timeline = (report.get("timeline") or {}).get("data") or {}
    first, last = timeline.get("start_frame"), timeline.get("max_key_frame")
    return {
        "refused_frame": ("frame", (str(last), str(last + 1), str(first))),
        "refused_candidates": ("candidate 0", ("bone.holder",)),
        "refused_preview": ("preview", ("real-time",)),
    }


def refusal_problems(report):
    problems = []
    for name in sorted(FIXTURES):
        for key, (names, also) in sorted(the_refusals(name, report[name]).items()):
            held = the_answer(report[name], key)
            if held["ok"]:
                problems.append("%s 的 %s 没有被拒绝，答案是 %r" % (name, key, held["data"]))
                continue
            said = held["said"]
            if names not in said:
                problems.append("%s 的 %s 点不出是哪一条（没有 %r）：%s" % (name, key, names, fold(said, 300)))
            for word in also:
                if word not in said:
                    problems.append("%s 的 %s 没有 %r：%s" % (name, key, word, fold(said, 300)))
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

    def test_every_fixture_reads_its_own_documented_numbers(self):
        problems = answer_problems(self.reading["report"])
        self.assertEqual(problems, [], "\n".join(problems))
        for name in sorted(FIXTURES):
            frame = PRINTED_FRAME[name]
            data = the_answer(self.reading["report"][name], "frame_%d" % frame)["data"]
            candidate = the_candidate(data)
            print("[T170] %s frame %d: %r worst=%r parts=%r"
                  % (name, frame, {tier: numbers_of(the_tier(candidate, tier)) for tier in TIERS},
                     the_worst(candidate), data.get("parts")))

    def test_each_of_the_three_refusals_names_itself(self):
        problems = refusal_problems(self.reading["report"])
        self.assertEqual(problems, [], "\n".join(problems))
        for key in sorted(the_refusals("leg-through-skirt", self.reading["report"]["leg-through-skirt"])):
            print("[T170] %s: %s" % (key, fold(the_answer(self.reading["report"]["leg-through-skirt"], key)["said"],
                                                200)))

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
            tier = run["report"]["leg-through-skirt"]["frame_12"]["data"]["candidates"][0]["tiers"]["hard_to_hard"]
            tier["deepest"] = 1.0
            tier["depth_squared_sum"] = 4.0

        problems = answer_problems(doctored(without_the_baseline)["report"])
        self.assertTrue(problems, "扣基线之前的几何量（1.00）被当成了答案")
        self.assertIn("第 12 帧", " ".join(problems))
        print("[T170] counter-proof (no baseline): %s" % problems[0][:220])

    def test_a_rest_pose_that_crosses_is_red(self):
        def resting_crosses(run):
            run["report"]["leg-through-skirt"]["frame_0"]["data"]["candidates"][0]["tiers"]["hard_to_hard"]["vertices"] = 4

        problems = answer_problems(doctored(resting_crosses)["report"])
        self.assertTrue(problems, "静置姿态自己的 0.25 被算成了穿透")
        self.assertIn("第 0 帧", " ".join(problems))
        print("[T170] counter-proof (a rest pose crossing): %s" % problems[0][:220])

    def test_a_shared_vertex_owned_by_the_last_material_is_red(self):
        def owned_by_the_last(run):
            candidate = run["report"]["shared-corner-across-parts"]["frame_10"]["data"]["candidates"][0]
            candidate["tiers"]["hard_to_hard"] = {"vertices": 0, "deepest": 0.0, "depth_squared_sum": 0.0}
            candidate["worst"] = None

        problems = answer_problems(doctored(owned_by_the_last)["report"])
        self.assertTrue(problems, "共用顶点归了「最后一个引用它的材质」（读数是零）被接受了")
        self.assertIn("第 10 帧", " ".join(problems))
        print("[T170] counter-proof (owned by the last material): %s" % problems[0][:220])

    def test_a_fold_that_forms_a_pair_is_red(self):
        def folded(run):
            candidate = run["report"]["fold-within-one-part"]["frame_0"]["data"]["candidates"][0]
            candidate["tiers"]["hard_to_hard"] = {"vertices": 2, "deepest": 2.0, "depth_squared_sum": 8.0}

        problems = answer_problems(doctored(folded)["report"])
        self.assertTrue(problems, "同部位的两片被凑成了一对（2 个顶点 2.00）被接受了")
        self.assertIn("内折第 0 帧", " ".join(problems))
        print("[T170] counter-proof (a fold that forms a pair): %s" % problems[0][:220])

    def test_a_rest_pose_the_engine_carried_off_the_bind_pose_is_red(self):
        def carried_off_the_bind(run):
            candidate = run["report"]["rest-ik-pull"]["frame_0"]["data"]["candidates"][0]
            candidate["tiers"]["hard_to_hard"] = {"vertices": 4, "deepest": 0.174468994140625,
                                                  "depth_squared_sum": 0.0659660592500586}
            candidate["worst"] = {"a": "\u5c0f\u7247", "b": "\u636e\u308f\u308a\u9762", "vertex": 4,
                                  "depth": 0.174468994140625}

        problems = answer_problems(doctored(carried_off_the_bind)["report"])
        self.assertTrue(problems, "引擎自己的静置姿态（IK 解把它带离绑定姿态）留下了半格残量，却被当成零")
        self.assertIn("引擎静置第 0 帧", " ".join(problems))
        print("[T170] counter-proof (a rest pose off the bind pose): %s" % problems[0][:220])

    def test_a_trial_that_is_not_promised_is_red(self):
        def hidden(run):
            [one for one in run["table"]["operators"] if one["name"] == "try_poses"][0]["visible"] = False

        problems = table_problems(doctored(hidden)["table"])
        self.assertTrue(problems, "藏在内部条目里的 try_poses 被当成了承诺")
        self.assertIn("visible", " ".join(problems))
        print("[T170] counter-proof (not visible): %s" % problems[0][:220])

    def test_a_refusal_that_says_nothing_is_red(self):
        def quiet(run):
            run["report"]["leg-through-skirt"]["refused_candidates"] = {"ok": False, "data": None,
                                                                        "text": "it failed"}

        problems = refusal_problems(doctored(quiet)["report"])
        self.assertTrue(problems, "一句点不出第几个候选、哪根骨的失败被当成了具名拒绝")
        self.assertIn("candidate 0", " ".join(problems))
        print("[T170] counter-proof (a nameless refusal): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
