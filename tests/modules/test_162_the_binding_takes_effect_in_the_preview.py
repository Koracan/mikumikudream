#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""绑定在预览里生效：被绑节点贴在它挂的那根骨上，模型之间按依赖层求值。

被绑节点的 local 不含它自己的 rest 偏移，所以无键、偏移为零时它的世界与被挂的骨逐位相等；拖那根骨它跟着走。
父骨是 足ＩＫ 时那条链解到新的目标，父骨由控制器链驱动时它也跟着链走，绑定点本身是控制器时链的手柄跟到
另一份模型上。依赖层：没有绑定的模型先算，一层一层往后，三层链与两层链各自正确且不同。导出预览与实时预览
在同一帧交出同一份姿态。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import product_exe                                                     # noqa: E402
import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t162-the-binding-in-the-preview")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
IK_MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
ARMS = os.path.join(FIXTURES, "arms-without-ik.pmx")
APPEND = os.path.join(FIXTURES, "append-chain.pmx")
MARK = "[T162] "
#: 链解到目标上离目标还有多远：链是迭代解出来的，判的是「落在目标上」而不是逐位相等。
REACH = 1e-2

SCRIPT = r"""
import json
import os
import sys

import mmdm

IK_MODEL, ARMS, APPEND, WORK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]


def call(_operator, **params):
    try:
        answer = mmdm.invoke_operator(_operator, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:600],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def fresh(*paths):
    call("new_project")
    for path in paths:
        call("add_model", path=path)


def worlds(row, tag):
    # 那一个模型的每一根骨在这一帧的世界矩阵，按骨名读，读到的那一份就是画面上的那一份。
    call("select_row", row=row)
    path = os.path.join(WORK, "bones-%s.jsonl" % tag)
    answer = call("dump_bones", output=path)
    found = {}
    if not os.path.isfile(path):
        return {"ok": False, "problem": "no product at %s: %r" % (path, answer), "bones": found}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            found[one["bone"]] = one["m"]
    return {"ok": True, "bones": found}


def place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def apart(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


def chain_named(model, name):
    call("select_row", row=model)
    for one in (call("ik_chains")["data"] or {}).get("chains") or []:
        if one.get("name") == name:
            return one
    return None


out = {}

# 一：无键、偏移为零时被绑的骨贴在它挂的骨上；拖那根骨（同一帧另一个值），它跟着走。
fresh(IK_MODEL, ARMS)
out["bind"] = call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2",
                   target_bone="左手首")
out["still"] = {"prop": worlds("model:0", "still-prop"), "hand": worlds("model:1", "still-hand")}
out["drag"] = call("motion_set_key", model="#2", name="センター", frame=0, translation=[1.0, 2.3, 0.0])
out["dragged"] = {"prop": worlds("model:0", "dragged-prop"), "hand": worlds("model:1", "dragged-hand")}

# 二：父骨自己由控制器链驱动：链把那只手移开，挂在它上面的骨跟着它走。
fresh(IK_MODEL, ARMS)
out["arm_key_0"] = call("motion_set_key", model="#2", name="left_arm_ik", frame=0,
                        translation=[0.0, 0.0, 0.0])
out["arm_key_30"] = call("motion_set_key", model="#2", name="left_arm_ik", frame=30,
                         translation=[0.0, 3.0, 0.0])
call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2", target_bone="左手首")
out["driven"] = {}
for frame in (0, 15, 30):
    call("set_frame", frame=frame)
    out["driven"][str(frame)] = {"prop": worlds("model:0", "driven-%d-prop" % frame),
                                 "hand": worlds("model:1", "driven-%d-hand" % frame)}

# 三：IK 骨当绑定点：它自己贴在父骨上，那条链解到新的目标。
fresh(IK_MODEL, APPEND)
out["leg_before"] = {"leg": worlds("model:0", "leg-before"),
                     "other": worlds("model:1", "leg-other"),
                     "chain": chain_named("model:0", "左足ＩＫ")}
out["ik_bind"] = call("external_parent", model="#1", node="左足ＩＫ", frame=0, target_model="#2",
                      target_bone="回転付与子")
out["leg_after"] = {"leg": worlds("model:0", "leg-after"),
                    "other": worlds("model:1", "leg-after-other"),
                    "chain": chain_named("model:0", "左足ＩＫ")}

# 四：控制器当绑定点：链的手柄站在另一份模型的那根骨上，链把那一段拉过去。
fresh(ARMS, ARMS)
out["hand_key"] = call("motion_set_key", model="#1", name="left_arm_ik", frame=0,
                       translation=[0.0, 0.0, 0.0])
out["carrier_key"] = call("motion_set_key", model="#2", name="センター", frame=0,
                          translation=[-0.5, 2.0, 0.0])
out["arm_before"] = {"arms": worlds("model:0", "arm-before"),
                     "carrier": worlds("model:1", "carrier-before"),
                     "chain": chain_named("model:0", "left_arm_ik")}
out["arm_bind"] = call("external_parent", model="#1", node="left_arm_ik", frame=0, target_model="#2",
                       target_bone="左手首")
out["arm_after"] = {"arms": worlds("model:0", "arm-after"),
                    "carrier": worlds("model:1", "carrier-after"),
                    "chain": chain_named("model:0", "left_arm_ik")}

# 五：依赖层。三层：C 挂 B、B 挂 A；两层：C 直接挂 A。两者的结果不同，各自是它那一层的答案。
# C 是 #1、B 是 #2、A 是 #3：模型的顺序与层的顺序相反，所以「按模型的顺序算」交不出这三层里的答案。
# 第四份模型谁也不挂：它与 A 同在第一层，所以这一层里有两份模型（层内不是一个）。
fresh(IK_MODEL, IK_MODEL, IK_MODEL, IK_MODEL)
out["three_c_on_b"] = call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2",
                           target_bone="左足首")
out["three_b_on_a"] = call("external_parent", model="#2", node="全ての親", frame=0, target_model="#3",
                           target_bone="左足首")
out["three"] = {"c": worlds("model:0", "three-c"), "b": worlds("model:1", "three-b"),
                "a": worlds("model:2", "three-a"), "free": worlds("model:3", "three-free")}
fresh(IK_MODEL, IK_MODEL, IK_MODEL)
out["two_c_on_a"] = call("external_parent", model="#1", node="全ての親", frame=0, target_model="#3",
                         target_bone="左足首")
out["two"] = {"c": worlds("model:0", "two-c"), "a": worlds("model:2", "two-a")}

# 六：导出预览与实时预览在同一帧交出同一份姿态，而被绑的骨就在它挂的那根骨上。
fresh(IK_MODEL, ARMS)
out["preview_key_0"] = call("motion_set_key", model="#2", name="センター", frame=0,
                            translation=[0.5, 1.0, 0.0])
out["preview_key_20"] = call("motion_set_key", model="#2", name="センター", frame=20,
                             translation=[1.0, 2.0, 0.0])
out["preview_bind"] = call("external_parent", model="#1", node="全ての親", frame=0, target_model="#2",
                           target_bone="左手首")
out["preview"] = {}
for preview in ("export", "real-time"):
    out["preview"][preview] = call("set_preview", name=preview)
    call("set_frame", frame=10)
    out["preview"][preview] = {"prop": worlds("model:0", "preview-%s-prop" % preview),
                               "hand": worlds("model:1", "preview-%s-hand" % preview)}

print("%s%s" % (sys.argv[5], json.dumps(out, ensure_ascii=False, sort_keys=True)))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def apart(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


_RUN = {}


def the_read():
    if "run" in _RUN:
        return _RUN["run"]
    missing = [path for path in (MMDM, IK_MODEL, ARMS, APPEND) if not os.path.isfile(path)]
    if missing:
        raise AssertionError("this criterion cannot run: %r are not there (looked for the executable at %s and"
                             " the fixtures in %s; mise run build makes the first one)"
                             % (missing, MMDM, FIXTURES))
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    work = os.path.join(TMP, "work")
    os.makedirs(work)
    script = os.path.join(TMP, "the-binding-in-the-preview.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(SCRIPT)
    done = subprocess.run([MMDM, "python", script, "--", IK_MODEL, ARMS, APPEND, work, MARK],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise AssertionError("the script did not run (rc=%d): %s"
                             % (done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the script printed no reading line: %s"
                             % fold((done.stdout or "") + (done.stderr or "")))
    _RUN["run"] = report
    return report


def broken(read, *names):
    problems = []
    for name in names:
        answer = read[name]
        if answer.get("ok") is not True:
            problems.append("%s did not run: %s" % (name, fold(str(answer.get("text") or answer.get("error")))))
    return problems


def bones_of(read, group, model, bone):
    held = read[group][model]
    if not held.get("ok"):
        return None, "%s %s carries no pose: %s" % (group, model, held.get("problem"))
    found = held["bones"].get(bone)
    if found is None:
        return None, "%s %s carries no bone named %r" % (group, model, bone)
    return found, None


class TheBindingTakesEffectInThePreviewTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = the_read()

    def test_a_parentless_node_stands_on_the_bone_it_hangs_on_and_follows_it(self):
        read = self.read
        problems = broken(read, "bind", "drag")
        for group in ("still", "dragged"):
            prop, why = bones_of(read, group, "prop", "全ての親")
            hand, why2 = bones_of(read, group, "hand", "左手首")
            problems.extend([line for line in (why, why2) if line])
            if prop is None or hand is None:
                continue
            if prop != hand:
                problems.append("at %s the prop's root reads %r while the hand it hangs on reads %r: a node with no"
                                " key and no offset stands on the bone it hangs on" % (group, prop, hand))
        still, _ = bones_of(read, "still", "prop", "全ての親")
        dragged, _ = bones_of(read, "dragged", "prop", "全ての親")
        if still is not None and dragged is not None and still == dragged:
            problems.append("dragging the hand on that same frame moved the prop nowhere (%r): the binding reads the"
                            " hand of the frame, not a snapshot of it" % (still,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe prop's root is the hand's world at both readings, and it moved with the hand" % MARK)

    def test_a_node_hanging_on_a_bone_a_chain_drives_follows_the_chain(self):
        read = self.read
        problems = broken(read, "arm_key_0", "arm_key_30")
        seen = {}
        for frame in ("0", "15", "30"):
            group = read["driven"][frame]
            prop, why = None, None
            hand, why2 = None, None
            prop = group["prop"]["bones"].get("全ての親")
            hand = group["hand"]["bones"].get("左手首")
            if prop is None or hand is None:
                problems.append("frame %s carries no pose of one of the two models" % frame)
                continue
            seen[frame] = hand
            if prop != hand:
                problems.append("at frame %s the prop reads %r while the hand the controller chain moved reads %r"
                                % (frame, prop, hand))
        if len(seen) == 3 and seen["0"] == seen["30"]:
            problems.append("the chain moved the hand nowhere between frames 0 and 30 (%r), so this criterion has"
                            " nothing to follow" % (seen["0"],))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe prop follows a hand the controller half moved, on the keys and between them" % MARK)

    def test_an_ik_bone_hangs_on_the_other_model_and_its_chain_solves_to_it(self):
        read = self.read
        problems = broken(read, "ik_bind")
        leg, why = bones_of(read, "leg_after", "leg", "左足ＩＫ")
        other, why2 = bones_of(read, "leg_after", "other", "回転付与子")
        problems.extend([line for line in (why, why2) if line])
        if leg is not None and other is not None:
            if leg != other:
                problems.append("the IK bone reads %r while the bone it hangs on reads %r: its own rest offset is not"
                                " part of a local that is measured from the bone it hangs on" % (leg, other))
            foot, why3 = bones_of(read, "leg_after", "leg", "左足首")
            if why3:
                problems.append(why3)
            elif apart(place(foot), place(other)) > REACH:
                problems.append("the chain's end reads %r while the goal it hangs on stands at %r: binding the IK bone"
                                " moves the goal, so the chain solves to the new one"
                                % (place(foot), place(other)))
        before = read["leg_before"]["chain"] or {}
        after = read["leg_after"]["chain"] or {}
        if not before or not after:
            problems.append("the leg's chain reads empty on one side: %r / %r" % (before, after))
        elif before.get("goal_world") == after.get("goal_world"):
            problems.append("the chain's goal did not move (%r): the binding put it on another model's bone"
                            % (before.get("goal_world"),))
        elif other is not None and apart(after["goal_world"], place(other)) > 1e-5:
            problems.append("the chain's goal reads %r while the bone the IK bone hangs on reads %r"
                            % (after.get("goal_world"), place(other)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe bound IK bone sits on the other model's bone and its chain reaches it" % MARK)

    def test_a_controller_hangs_and_the_chain_its_handle_drives_follows(self):
        read = self.read
        problems = broken(read, "hand_key", "carrier_key", "arm_bind")
        wrist, why = bones_of(read, "arm_after", "arms", "左手首")
        carrier, why2 = bones_of(read, "arm_after", "carrier", "左手首")
        problems.extend([line for line in (why, why2) if line])
        if wrist is not None and carrier is not None and apart(place(wrist), place(carrier)) > REACH:
            problems.append("the chain's end reads %r while the handle it pulls to stands at %r on the other model"
                            % (place(wrist), place(carrier)))
        before = read["arm_before"]["chain"] or {}
        after = read["arm_after"]["chain"] or {}
        if not before or not after:
            problems.append("the arm chain reads empty on one side: %r / %r" % (before, after))
        elif before.get("goal_world") == after.get("goal_world"):
            problems.append("the handle did not move (%r): a bound controller stands on the bone it hangs on"
                            % (before.get("goal_world"),))
        elif carrier is not None and apart(after["goal_world"], place(carrier)) > 1e-5:
            problems.append("the handle reads %r while the bone the controller hangs on reads %r"
                            % (after.get("goal_world"), place(carrier)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe bound controller's handle reads the other model's bone and the chain pulls the arm there" % MARK)

    def test_the_models_are_evaluated_in_layers(self):
        read = self.read
        problems = broken(read, "three_c_on_b", "three_b_on_a", "two_c_on_a")
        a = (read["three"]["a"]["bones"] or {}).get("左足首")
        b_root = (read["three"]["b"]["bones"] or {}).get("全ての親")
        b = (read["three"]["b"]["bones"] or {}).get("左足首")
        c_root = (read["three"]["c"]["bones"] or {}).get("全ての親")
        free_root = (read["three"]["free"]["bones"] or {}).get("全ての親")
        two_a = (read["two"]["a"]["bones"] or {}).get("左足首")
        two_c = (read["two"]["c"]["bones"] or {}).get("全ての親")
        for name, value in (("A 左足首", a), ("B 全ての親", b_root), ("B 左足首", b), ("C 全ての親", c_root),
                            ("A 左足首", two_a), ("C 全ての親", two_c), ("free 全ての親", free_root)):
            if value is None:
                problems.append("the %s of this scene was not read" % name)
        if problems:
            self.assertEqual(problems, [], "\n".join(problems))
        if b_root != a:
            problems.append("B's root reads %r while A's 左足首 reads %r: a model that hangs on another model reads"
                            " that model's world of this frame" % (b_root, a))
        if c_root != b:
            problems.append("C's root reads %r while B's 左足首 reads %r: C hangs on B, so it stands a layer after"
                            " B and reads what B answered" % (c_root, b))
        if c_root == a:
            problems.append("C's root reads A's 左足首 (%r) in the three-layer scene: that is the two-layer answer,"
                            " so the layer between them was not evaluated first" % (a,))
        if two_c != two_a:
            problems.append("with C hanging straight on A its root reads %r while A's 左足首 reads %r"
                            % (two_c, two_a))
        if two_c == c_root:
            problems.append("the two-layer scene answers what the three-layer one answers (%r): the layer B stands in"
                            " changed nothing" % (two_c,))
        if free_root is not None and place(free_root) != [0.0, 0.0, 0.0]:
            problems.append("the model that hangs on nothing reads its root at %r: a binding of another model moved it"
                            % (place(free_root),))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthree layers answer %r and two layers answer %r, each on the bone it hangs on"
              % (MARK, [round(v, 3) for v in c_root[:3]], [round(v, 3) for v in two_c[:3]]))

    def test_the_two_previews_hand_out_the_same_pose_on_the_same_frame(self):
        read = self.read
        problems = broken(read, "preview_bind", "preview_key_0", "preview_key_20")
        for preview in ("export", "real-time"):
            if not read["preview"][preview]["prop"].get("ok") or not read["preview"][preview]["hand"].get("ok"):
                problems.append("the %s preview handed out no pose" % preview)
        if not problems:
            for model, bone in (("prop", "全ての親"), ("hand", "左手首")):
                exported = read["preview"]["export"][model]["bones"].get(bone)
                live = read["preview"]["real-time"][model]["bones"].get(bone)
                if exported is None or live is None:
                    problems.append("the %s preview carries no %s" % (model, bone))
                elif exported != live:
                    problems.append("the two previews read %r %s as %r and %r: both walk the world the same way"
                                    % (model, bone, exported, live))
            prop = read["preview"]["export"]["prop"]["bones"].get("全ての親")
            hand = read["preview"]["export"]["hand"]["bones"].get("左手首")
            if prop is not None and hand is not None and prop != hand:
                problems.append("at the frame both previews were read the prop reads %r while the hand reads %r: the"
                                " comparison would hold for the wrong reason" % (prop, hand))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sboth previews hand out one pose on frame 10, with the prop on the hand" % MARK)


if __name__ == "__main__":
    unittest.main()
