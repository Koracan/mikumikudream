#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""被刚体驱动的骨跟着被转动的宿主骨走：转手腕，袖子按当帧的偏移跟着转，分数跟着变，答案说得出这件事。

样机只有一份：袖的骨挂着动态球、父是左手首，布面上压着袖面（见 assets/fixtures/disciplines.md）。零点由空候选
给出，转 15 度与 30 度各一次、再转 -30 度一次；三次的数都由几何手算得出来（0.5cosθ ∓ sinθ 减掉静置基线 0.5），
所以判的不是"变了"，是"变成那个数"。近似自陈的三个计数也在这份样机上说得清：转手腕时袖是刚性跟随的那一根、
布与アンカー停在真值上（后者是关节相连、宿主骨没动的那一类）。
"""
import json
import math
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

TMP = tmp_root.tmp_dir("t174-the-sleeve-follows-the-wrist")
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MARK = "[T174] "
TIERS = ("hard_to_hard", "hard_to_soft", "soft_to_soft")
NUMBERS = ("vertices", "deepest", "depth_squared_sum")
#: 被转的宿主骨、被它驱动的骨，以及转的两次角度（度，绕 y 轴）：资产自己的骨名。
HOST = "\u5de6\u624b\u9996"
DRIVEN = "\u8896"
#: 转多少度，读到什么（几何手算：z = 0.5cosθ ∓ sinθ，减掉静置基线 0.5 之后最深的那一对）。
TURNS = (15.0, 30.0, -30.0)
#: 每一次最深那一个顶点的下标：正角度抬起的是 x = -1 那一对（4 与 7），负角度换成 x = +1 那一对（5 与 6）。
DEEPEST_VERTEX = {15.0: 4, 30.0: 4, -30.0: 5}
#: 这一份样机有几根骨，以及一个候选转宿主骨时答案要说的那两个数。
BONES = 4
FOLLOWED_WHEN_TURNED = 1
KEPT_WHEN_TURNED = 2
#: 第二份样机的根骨与它的骨数：转它的时候，它下面既没被点名、也没被带走的那两根普通骨也跟着走了。
ROOT_BONE = "\u5168\u3066\u306e\u89aa"
ROOT_BONES = 5
ROOT_FOLLOWED = 2

SCRIPT = """
import json
import sys

import mmdm

MODEL, MOTION, MARK, HOST, DRIVEN, TURNS, ROOT_MODEL, ROOT_MOTION, ROOT = (
    sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], json.loads(sys.argv[6]), sys.argv[7],
    sys.argv[8], sys.argv[9])


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "text": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_group(bone, degrees):
    return [[bone, 0.0, 1.0, 0.0, degrees * 3.141592653589793 / 180.0]]


report = {}
call("new_project")
call("add_model", path=MODEL)
call("select_row", row="model:0")
call("open_motion", path=MOTION)
call("set_start_frame", frame=0)
call("set_preview", name="export")
report["zero"] = call("try_poses", frame=30)
for degrees in TURNS:
    report["turn:%r" % (degrees,)] = call("try_poses", frame=30, candidates=[a_group(HOST, degrees)])
report["driven_turned"] = call("try_poses", frame=30, candidates=[a_group(DRIVEN, 30.0)])
report["two"] = call("try_poses", frame=30, candidates=[a_group(HOST, 30.0), a_group(HOST, 15.0)])
# the second scene: a root whose subtree is two driven bones and two plain bones below them.
call("new_project")
call("add_model", path=ROOT_MODEL)
call("select_row", row="model:0")
call("open_motion", path=ROOT_MOTION)
call("set_start_frame", frame=0)
call("set_preview", name="export")
report["root_zero"] = call("try_poses", frame=10)
report["root_turn"] = call("try_poses", frame=10, candidates=[a_group(ROOT, 20.0)])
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
    path = os.path.join(TMP, "the_sleeve_follows_the_wrist.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    model = os.path.join(ROOT, "assets", "fixtures", "sleeve-carried-by-the-wrist.pmx")
    motion = os.path.join(ROOT, "assets", "fixtures", "sleeve-carried-by-the-wrist.vmd")
    root_model = os.path.join(ROOT, "assets", "fixtures", "deform-after-physics.pmx")
    root_motion = os.path.join(ROOT, "assets", "fixtures", "deform-after-physics.vmd")
    done = subprocess.run([MMDM, "python", path, "--", model, motion, MARK, HOST, DRIVEN, json.dumps(list(TURNS)),
                           root_model, root_motion, ROOT_BONE],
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


def the_approximation(report, key):
    return the_answer(report, key)["data"].get("approximation") or {}


def soft(candidate):
    """被驱动的骨的四个角是软的（它主导权重落在物理骨上），所以它们之间的穿透落在软对软那一档。"""
    return ((candidate or {}).get("tiers") or {}).get("soft_to_soft") or {}


def hard(candidate):
    return ((candidate or {}).get("tiers") or {}).get("hard_to_hard") or {}


def the_deepest(candidate):
    return (candidate or {}).get("worst")


def hand_computed(degrees):
    """几何写的那个数：四个角的 z 是 0.5cosθ ∓ sinθ（∓ 对 x = ±1 的那一对），减掉静置基线 0.5。

    哪一对抬起来由 θ 的符号定：θ 为正时是 x = -1 那一对，为负时是 x = +1 那一对，所以取 |sinθ| 与
    cosθ 相加的那个是抬起来的。"""
    theta = math.radians(degrees)
    lifted = 0.5 * math.cos(theta) + abs(math.sin(theta)) - 0.5
    sunk = 0.5 * math.cos(theta) - abs(math.sin(theta)) - 0.5
    return lifted, sunk


def closes(one, other, tolerance=1e-5):
    return abs(float(one) - float(other)) <= tolerance


def follow_problems(report):
    """转宿主骨若干度：被驱动的骨按手算的那个深度跟着走，三个数与最深那一次的归属都对得上。"""
    problems = []
    for degrees in TURNS:
        key = "turn:%r" % (degrees,)
        candidates = the_candidates(report, key)
        if len(candidates) != 1:
            problems.append("%s 答了 %d 个候选：一个候选的调用只答一个" % (key, len(candidates)))
            continue
        lifted, sunk = hand_computed(degrees)
        held = soft(candidates[0])
        if held.get("vertices") != 2:
            problems.append("%s 的软对软读到 %r 个顶点：抬起来的那一对角是两个，落下去的那一对在零处截断"
                            % (key, held.get("vertices")))
        if not closes(held.get("deepest", 0.0), lifted):
            problems.append("%s 的最深是 %r，手算的偏移是 %r（0.5cosθ + sinθ - 0.5）"
                            % (key, held.get("deepest"), lifted))
        if not closes(held.get("depth_squared_sum", 0.0), 2.0 * lifted * lifted):
            problems.append("%s 的平方和是 %r，手算的是 %r（两个角、每个 %r）"
                            % (key, held.get("depth_squared_sum"), 2.0 * lifted * lifted, lifted))
        if sunk > 0.0:
            problems.append("%s 手算出另一个角也是正的（%r）：这份样机不该走到那种角度" % (key, sunk))
        deepest = the_deepest(candidates[0]) or {}
        if deepest.get("vertex") != DEEPEST_VERTEX[degrees]:
            problems.append("%s 最深那一次的顶点是 %r，几何说该是 %r"
                            % (key, deepest.get("vertex"), DEEPEST_VERTEX[degrees]))
        if not closes(deepest.get("depth", 0.0), lifted):
            problems.append("%s 最深那一次读 %r，与软对软那一档的 %r 不是同一处"
                            % (key, deepest.get("depth"), held.get("deepest")))
        for tier in TIERS:
            if tier != "soft_to_soft" and (candidates[0]["tiers"].get(tier) or {}).get("vertices") not in (0, None):
                problems.append("%s 的 %s 也读到了穿透：这份样机上只有被驱动的骨那一侧会穿进去" % (key, tier))
    return problems


def direction_problems(report):
    """动那根骨与不动那根骨之间确实变，方向与几何一致：不转时三个数是零，转得越多最深越大。"""
    problems = []
    zero = the_candidates(report, "zero")
    if len(zero) != 1:
        return ["空候选答了 %d 个候选" % (len(zero),)]
    if soft(zero[0]).get("vertices") not in (0, None):
        problems.append("不转的时候软对软读到 %r 个顶点：静置基线上同一对已经被扣到零" % (soft(zero[0]),))
    if the_deepest(zero[0]) is not None:
        problems.append("不转的时候最深那一次是 %r：没有穿透时它该是 null" % (the_deepest(zero[0]),))
    small = the_candidates(report, "turn:%r" % (TURNS[0],))
    large = the_candidates(report, "turn:%r" % (TURNS[1],))
    if len(small) != 1 or len(large) != 1:
        return problems + ["%r 与 %r 没有都答出一个候选" % (TURNS[0], TURNS[1])]
    if not float(soft(small[0]).get("deepest", 0.0)) < float(soft(large[0]).get("deepest", 0.0)):
        problems.append("转 30 度的最深（%r）没有比转 15 度（%r）更深：0.5cosθ + sinθ 在 0..90 度上单调增"
                        % (soft(large[0]).get("deepest"), soft(small[0]).get("deepest")))
    flipped = the_candidates(report, "turn:%r" % (TURNS[2],))
    if len(flipped) != 1:
        return problems + ["反着转那一次没有答出一个候选"]
    if (the_deepest(flipped[0]) or {}).get("vertex") == (the_deepest(large[0]) or {}).get("vertex"):
        problems.append("正反各转 30 度，最深那一次落在同一个顶点 %r：换方向抬起的是另一对角"
                        % ((the_deepest(large[0]) or {}).get("vertex"),))
    return problems


def approximation_problems(report):
    """近似自陈：转宿主骨时被驱动的那一根是刚性跟随，其余停在真值上；物理一步没推，没有跳过任何部位对。"""
    problems = []
    for key, followed, kept in (("zero", 0, BONES), ("turn:30.0", FOLLOWED_WHEN_TURNED, KEPT_WHEN_TURNED)):
        held = the_approximation(report, key)
        if held.get("rigidly_followed_bones") != followed:
            problems.append("%s 的 rigidly_followed_bones 是 %r，期望 %r"
                            % (key, held.get("rigidly_followed_bones"), followed))
        if held.get("bones_kept_at_truth") != kept:
            problems.append("%s 的 bones_kept_at_truth 是 %r，期望 %r（这一份样机一共 %d 根骨）"
                            % (key, held.get("bones_kept_at_truth"), kept, BONES))
        if held.get("physics_stepped") is not False:
            problems.append("%s 的 physics_stepped 是 %r：试算一步物理都不推"
                            % (key, held.get("physics_stepped")))
        if held.get("skipped_part_pairs") not in ([], None):
            problems.append("%s 的 skipped_part_pairs 是 %r：这次调用没有跳过任何部位对"
                            % (key, held.get("skipped_part_pairs")))
    driven = the_approximation(report, "driven_turned")
    if driven.get("rigidly_followed_bones") not in (0, None):
        problems.append("转被驱动的那一根自己时 rigidly_followed_bones 是 %r：调用方点名要转的骨按它的角度落，"
                        "不是被带走的" % (driven.get("rigidly_followed_bones"),))
    if driven.get("bones_kept_at_truth") != BONES - 1:
        problems.append("转被驱动的那一根自己时 bones_kept_at_truth 是 %r，期望 %r"
                        % (driven.get("bones_kept_at_truth"), BONES - 1))
    return problems


def kept_at_truth_problems(report):
    """停在真值上的那一个数只答"没动"：转一根骨，它下面靠自己的 local 跟着走的普通骨不算在里头。

    这是两种算法分道的地方——按"骨数 − 被点名的 − 被带走的"数，这两根会被算成停在真值上，而它们的世界矩阵
    明明变了；答案里那个键的名字说的是后者。"""
    problems = []
    zero = the_approximation(report, "root_zero")
    if zero.get("bones_kept_at_truth") != ROOT_BONES:
        problems.append("第二份样机不转的时候 bones_kept_at_truth 是 %r，期望 %r"
                        % (zero.get("bones_kept_at_truth"), ROOT_BONES))
    turned = the_approximation(report, "root_turn")
    if turned.get("rigidly_followed_bones") != ROOT_FOLLOWED:
        problems.append("转根骨时 rigidly_followed_bones 是 %r，期望 %r"
                        % (turned.get("rigidly_followed_bones"), ROOT_FOLLOWED))
    if turned.get("bones_kept_at_truth") != 0:
        problems.append("转根骨时 bones_kept_at_truth 是 %r：它下面 %d 根骨里没有一根停在原处（拔起来的两根"
                        "是物理骨、另外两根跟着它们走），所以是 0"
                        % (turned.get("bones_kept_at_truth"), ROOT_BONES))
    return problems


def list_problems(report):
    """一次调用答的是一组：两个候选各一面，序号是它在列表里的位置。"""
    candidates = the_candidates(report, "two")
    if len(candidates) != 2:
        return ["两个候选的调用答了 %d 个候选" % (len(candidates),)]
    problems = []
    if [one.get("index") for one in candidates] != [0, 1]:
        problems.append("两个候选的序号是 %r" % ([one.get("index") for one in candidates],))
    alone_large = the_candidates(report, "turn:30.0")
    alone_small = the_candidates(report, "turn:15.0")
    if alone_large and soft(candidates[0]).get("deepest") != soft(alone_large[0]).get("deepest"):
        problems.append("混在两个里读到的 30 度是 %r，单独读是 %r"
                        % (soft(candidates[0]).get("deepest"), soft(alone_large[0]).get("deepest")))
    if alone_small and soft(candidates[1]).get("deepest") != soft(alone_small[0]).get("deepest"):
        problems.append("混在两个里读到的 15 度是 %r，单独读是 %r"
                        % (soft(candidates[1]).get("deepest"), soft(alone_small[0]).get("deepest")))
    return problems


def all_problems(report):
    return (follow_problems(report) + direction_problems(report) + approximation_problems(report)
            + kept_at_truth_problems(report) + list_problems(report))


def doctored(changes):
    report = json.loads(json.dumps(the_run()))
    changes(report)
    return report


class TheSleeveFollowsTheWristTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.report = the_run()

    def test_a_turned_host_bone_carries_the_driven_one_by_the_hand_computed_offset(self):
        problems = follow_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        for degrees in TURNS:
            candidate = the_candidates(self.report, "turn:%r" % (degrees,))[0]
            lifted, sunk = hand_computed(degrees)
            print("[T174] turn %+g deg: soft_to_soft=%r hand=%r/%r worst=%r"
                  % (degrees, soft(candidate), lifted, sunk,
                     json.dumps(the_deepest(candidate), ensure_ascii=False, sort_keys=True)))

    def test_the_score_moves_between_turning_and_not_turning(self):
        problems = direction_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T174] zero: %r" % (soft(the_candidates(self.report, "zero")[0]),))

    def test_the_answer_says_how_much_of_it_is_rigid_following(self):
        problems = approximation_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        for key in ("zero", "turn:30.0", "driven_turned"):
            print("[T174] %s approximation: %s"
                  % (key, json.dumps(the_approximation(self.report, key), ensure_ascii=False, sort_keys=True)))

    def test_two_candidates_of_one_call_answer_their_own_angles(self):
        problems = list_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T174] two: %r" % ([soft(one).get("deepest") for one in the_candidates(self.report, "two")],))

    def test_a_bone_that_moved_with_its_parent_is_not_counted_at_truth(self):
        problems = kept_at_truth_problems(self.report)
        self.assertEqual(problems, [], "\n".join(problems))
        for key in ("root_zero", "root_turn"):
            print("[T174] %s approximation: %s"
                  % (key, json.dumps(the_approximation(self.report, key), ensure_ascii=False, sort_keys=True)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """只改这一侧手里的读数：判据要拦的那几件事各红一次。"""

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control run is not green")

    def test_a_driven_bone_left_where_the_frame_had_it_is_red(self):
        def stayed(report):
            for degrees in TURNS:
                report["turn:%r" % (degrees,)]["data"]["candidates"][0]["tiers"]["soft_to_soft"] = {
                    "vertices": 0, "deepest": 0.0, "depth_squared_sum": 0.0}
                report["turn:%r" % (degrees,)]["data"]["candidates"][0]["worst"] = None

        problems = follow_problems(doctored(stayed)) + direction_problems(doctored(stayed))
        self.assertTrue(problems, "被驱动的骨留在当帧原地（分数不动）被当成了跟随")
        print("[T174] counter-proof (the driven bone stays put): %s" % problems[0][:220])

    def test_an_offset_that_is_not_the_hand_computed_one_is_red(self):
        def sloppy(report):
            report["turn:30.0"]["data"]["candidates"][0]["tiers"]["soft_to_soft"]["deepest"] = 0.5

        problems = follow_problems(doctored(sloppy))
        self.assertTrue(problems, "一个不是几何手算出来的偏移被接受了")
        print("[T174] counter-proof (an offset that is not the hand one): %s" % problems[0][:220])

    def test_an_answer_that_names_no_followed_bone_is_red(self):
        def quiet(report):
            report["turn:30.0"]["data"]["approximation"]["rigidly_followed_bones"] = 0
            report["turn:30.0"]["data"]["approximation"]["bones_kept_at_truth"] = BONES - 1

        problems = approximation_problems(doctored(quiet))
        self.assertTrue(problems, "一根刚性跟随的骨被说成零，而被转的骨又被算成停在真值上")
        print("[T174] counter-proof (an answer that names no followed bone): %s" % problems[0][:220])

    def test_a_count_that_calls_a_moved_bone_at_truth_is_red(self):
        def quiet(report):
            report["root_turn"]["data"]["approximation"]["bones_kept_at_truth"] = ROOT_BONES - ROOT_FOLLOWED - 1

        problems = kept_at_truth_problems(doctored(quiet))
        self.assertTrue(problems, "跟着被转的骨走掉的普通骨被算成了停在真值上")
        print("[T174] counter-proof (a moved bone counted at truth): %s" % problems[0][:220])

    def test_a_depth_that_does_not_flip_with_the_sign_of_the_turn_is_red(self):
        def same(report):
            report["turn:-30.0"]["data"]["candidates"][0]["worst"]["vertex"] = DEEPEST_VERTEX[30.0]

        problems = direction_problems(doctored(same))
        self.assertTrue(problems, "正反各转 30 度落在同一个顶点被接受了")
        print("[T174] counter-proof (the deepest vertex does not flip): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
