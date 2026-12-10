#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""烘焙把外部親折进被绑节点自己的键：三份产物一次烘出来，每份单独播都跟手走。

判据是行为：把产物的键按纯 FK 再播一遍（同一份 PMX，只装产物那一份动作，物理关掉），被绑节点的世界与导出预览
逐帧一致——被绑的节点站在另一份模型的手上，它自己骨架里的父骨离原点很远，所以少一次逆乘会错开一整段，不是
「模型站在原点」那一格看不见的错。被绑的节点进每帧有键的那一份，源里只有一个键的骨照旧只有一个键、没有键的
骨照旧没有；产物清单里折进去的那一行说得出号与骨名，同一份道具不绑的时候清单里没有这一行。PMX 逐字节不变，
产物的骨名全是它自己骨架里的骨：那条边一个字都没进 VMD。
"""
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                                           # noqa: E402
import product_exe                                                     # noqa: E402
import tmp_root                                                        # noqa: E402

TMP = tmp_root.tmp_dir("t166-the-bake-folds-the-edge-into-keys")
MMDM = product_exe.cli()
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROP = os.path.join(FIXTURES, "single-leg-ik.pmx")
CARRIER = os.path.join(FIXTURES, "arms-without-ik.pmx")
MARK = "[T166] "
LAST = 8
EVERY_FRAME = list(range(LAST + 1))
#: 两个浮点算式（折叠那一侧与消费者那一侧）各自舍入一次；观察到的差在 1e-7 量级，这里留四百倍。
TOLERANCE = 1e-4
#: 被绑节点自己的父骨离原点多远才算「逆乘这一下在这个场景里看得见」，单位是 MMD 的单位（约 8cm）。
AWAY = 0.5

CALLS = operator_call_support.prelude() + r"""
import hashlib
import json
import os
import struct
import sys


PROP, CARRIER, WORK, MARK = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
PRODUCTS = [os.path.join(WORK, name) for name in ("root-folded.vmd", "toe-folded.vmd", "carrier.vmd")]
PLAIN = os.path.join(WORK, "the-same-prop-unbound.vmd")
LAST = 8


def data_of(_operator, **params):
    answer = call(_operator, **params)
    if not answer["ok"]:
        raise SystemExit("%s(%r) failed: %s" % (_operator, params, answer["text"]))
    return answer["data"] or {}


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def wait():
    progress = {}
    for _ in range(200000):
        progress = data_of("export_progress")
        if progress.get("finished"):
            break
    return progress


def bones(tag):
    path = os.path.join(WORK, "bones-%s.jsonl" % tag)
    data_of("dump_bones", output=path)
    found = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            found[one["bone"]] = one["m"]
    return found


def an_image(models):
    rows = {}
    for index in range(models):
        data_of("select_row", row="model:%d" % index)
        for frame in range(LAST + 1):
            data_of("set_frame", frame=frame)
            rows["%d/%d" % (index, frame)] = bones("m%d-%d" % (index, frame))
    return rows


def place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def apart(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


def vmd_keys(path):
    with open(path, "rb") as handle:
        data = handle.read()
    count = struct.unpack_from("<i", data, 50)[0]
    keys, at = {}, 54
    for _ in range(count):
        name = data[at:at + 15].split(b"\x00")[0].decode("cp932")
        frame = struct.unpack_from("<I", data, at + 15)[0]
        keys.setdefault(name, []).append(frame)
        at += 111
    return dict(sorted(keys.items()))


def manifest_of(path):
    with open(os.path.splitext(path)[0] + ".manifest.json", encoding="utf-8") as handle:
        return json.load(handle)
"""

FOLDED = r"""
data_of("new_project")
data_of("_switch_physics", on=False)
for path in (PROP, PROP, CARRIER):
    data_of("add_model", path=path)
data_of("motion_set_key", model="#3", name="センター", frame=0, translation=[0.0, 0.0, 0.0])
data_of("motion_set_key", model="#3", name="センター", frame=LAST, translation=[2.0, -1.0, 0.5])
data_of("motion_set_key", model="#3", name="上半身", frame=LAST, rotation=[0.0, 0.2588190451, 0.0, 0.9659258263])
data_of("motion_set_key", model="#2", name="全ての親", frame=0, translation=[0.3, 1.2, 0.25])
data_of("external_parent", model="#1", node="全ての親", frame=0, target_model="#3", target_bone="左手首")
data_of("external_parent", model="#2", node="左つま先", frame=0, target_model="#3", target_bone="右手首")
before = {"prop": digest(PROP), "carrier": digest(CARRIER)}
data_of("set_preview", name="export")
preview = an_image(3)
data_of("export_baked_vmd", models=["#1", "#2", "#3"], paths=PRODUCTS, first_frame=0, last_frame=LAST)
progress = wait()
after = {"prop": digest(PROP), "carrier": digest(CARRIER)}

replay = {}
for index, path in enumerate(PRODUCTS):
    data_of("new_project")
    data_of("_switch_physics", on=False)
    data_of("add_model", path=(PROP if index < 2 else CARRIER))
    data_of("select_row", row="model:0")
    data_of("open_motion", path=path)
    for frame in range(LAST + 1):
        data_of("set_frame", frame=frame)
        replay["%d/%d" % (index, frame)] = bones("r%d-%d" % (index, frame))

out = {"ok": progress.get("ok"), "problem": progress.get("problem"), "pmx_unchanged": before == after,
       "products": [one.get("path") for one in progress.get("products") or []],
       "comparison": [], "folded_section": [], "keys": {}, "on_the_hand": [], "own_parent_away": []}
for index in range(len(PRODUCTS)):
    worst, where, missing, compared = 0.0, None, [], 0
    for frame in range(LAST + 1):
        want = preview["%d/%d" % (index, frame)]
        got = replay["%d/%d" % (index, frame)]
        for bone in sorted(want):
            if bone not in got:
                missing.append([frame, bone])
                continue
            compared += 1
            gap = max(abs(a - b) for a, b in zip(want[bone], got[bone]))
            if gap > worst:
                worst = gap
                where = [frame, bone, [round(v, 6) for v in place(want[bone])],
                         [round(v, 6) for v in place(got[bone])]]
    out["comparison"].append({"product": index, "bones": compared, "worst": worst, "worst_at": where,
                              "missing": missing})
    keys = vmd_keys(PRODUCTS[index])
    own = sorted(replay["%d/0" % index])
    manifest = manifest_of(PRODUCTS[index])
    out["keys"][str(index)] = keys
    out["folded_section"].append({
        "product": index,
        "section": manifest.get("folds"),
        "has_the_section": "folds" in manifest,
        "names_outside_the_model": [name for name in keys if name not in own],
    })

# 前提一：被绑的节点在预览里就站在它挂的那根骨上（这条边在这一场里是活的）。
for index, node, hand in ((0, "全ての親", "左手首"), (1, "左つま先", "右手首")):
    gap = 0.0
    for frame in range(LAST + 1):
        held = preview["%d/%d" % (index, frame)]
        carrier = preview["2/%d" % frame]
        gap = max(gap, apart(place(held[node]), place(carrier[hand])))
    out["on_the_hand"].append({"product": index, "node": node, "target": hand, "gap": gap})

# 前提二：被绑节点自己骨架里的父骨离原点多远——折叠里那一次逆乘错不得的那一段。
for frame in range(LAST + 1):
    held = preview["1/%d" % frame]
    out["own_parent_away"].append(min(apart(place(held["左足首"]), [0.0, 0.0, 0.0]),
                                      apart(place(held["全ての親"]), [0.0, 0.0, 0.0])))
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""

PLAIN_ARM = r"""
data_of("new_project")
data_of("_switch_physics", on=False)
data_of("add_model", path=PROP)
data_of("motion_set_key", model="#1", name="全ての親", frame=0, translation=[0.3, 1.2, 0.25])
data_of("export_baked_vmd", models=["#1"], paths=[PLAIN], first_frame=0, last_frame=LAST)
progress = wait()
manifest = manifest_of(PLAIN)
out = {"ok": progress.get("ok"), "problem": progress.get("problem"),
       "has_the_section": "folds" in manifest, "section": manifest.get("folds"),
       "keys": vmd_keys(PLAIN)}
print(MARK + json.dumps(out, ensure_ascii=False, sort_keys=True))
"""


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


_RUN = {}


def the_read(name, body):
    if name in _RUN:
        return _RUN[name]
    missing = [path for path in (MMDM, PROP, CARRIER) if not os.path.isfile(path)]
    if missing:
        raise AssertionError(
            "this criterion cannot run: %r are not there (looked for the executable at %r and the fixtures at %r, in"
            " that order; 'mise run build' makes the first one and the fixtures come with the checkout)"
            % (missing, MMDM, FIXTURES))
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    work = os.path.join(TMP, name)
    if not os.path.isdir(work):
        os.makedirs(work)
    driver = os.path.join(TMP, "the-%s-arm.py" % name)
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(CALLS + body)
    import subprocess
    done = subprocess.run([MMDM, "python", driver, "--", PROP, CARRIER, work, MARK], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=ROOT)
    if done.returncode != 0:
        raise AssertionError("the %s arm did not run (rc=%d): %s"
                             % (name, done.returncode, fold((done.stdout or "") + (done.stderr or ""))))
    report = None
    for line in (done.stdout or "").splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    if report is None:
        raise AssertionError("the %s arm printed no reading line: %s"
                             % (name, fold((done.stdout or "") + (done.stderr or ""))))
    _RUN[name] = report
    return report


def folded():
    return the_read("folded", FOLDED)


def plain():
    return the_read("plain", PLAIN_ARM)


def folded_targets(section):
    rows = (section or {}).get("targets") or []
    return sorted((row.get("model"), row.get("bone")) for row in rows)


class TheProductPlaysAsTheExportPreviewTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = folded()

    def test_every_product_replays_to_the_export_preview_bone_by_bone(self):
        read = self.read
        problems = []
        if read.get("ok") is not True:
            problems.append("the batch landed nothing: %r" % (read.get("problem"),))
        if len(read.get("products") or []) != 3:
            problems.append("the batch landed %r product(s), not one per model it named"
                            % (len(read.get("products") or []),))
        for one in read["comparison"]:
            if one["missing"]:
                problems.append("the product of row %d replays no bone %r (the preview carries it): the product"
                                " dropped a bone of its own model" % (one["product"], one["missing"][:4]))
            if one["bones"] == 0:
                problems.append("the product of row %d was compared bone by bone against nothing" % (one["product"],))
            if one["worst"] > TOLERANCE:
                where = one["worst_at"]
                problems.append("the product of row %d reads %r at frame %r while the export preview reads %r (gap"
                                " %.6g > %.0e): the keys of that bone do not stand it where the preview shows it"
                                % (one["product"], where[3], where[0], where[2], one["worst"], TOLERANCE))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s%d product(s) replay to the preview on frames %d..%d (widest gap %.3g, tolerance %.0e)"
              % (MARK, len(read["comparison"]), EVERY_FRAME[0], LAST,
                 max(one["worst"] for one in read["comparison"]), TOLERANCE))

    def test_the_props_stand_on_two_different_hands_and_their_parents_are_away_from_the_origin(self):
        read = self.read
        problems = []
        for one in read["on_the_hand"]:
            if one["gap"] > 1e-5:
                problems.append("in the preview the node %r of product %d reads %r while the %r it hangs on reads it"
                                " %.6g apart: this scene does not carry the edge the criterion is about"
                                % (one["node"], one["product"], one["node"], one["target"], one["gap"]))
        if len(read["on_the_hand"]) == 2 and read["on_the_hand"][0]["target"] == read["on_the_hand"][1]["target"]:
            problems.append("both products hang on the same target %r: a fold that mixed the two rows up would read"
                            " right here" % (read["on_the_hand"][0]["target"],))
        away = min(read["own_parent_away"] or [0.0])
        if away <= AWAY:
            problems.append("the bound node's own parent stands at most %.3g from the origin, so a fold that forgot"
                            " the inverse would still land within the tolerance: this scene cannot tell the two shapes"
                            " apart" % (away,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe two props hang on %r and %r, and the folded node's own parent stands at least %.3g away from the"
              " origin" % (MARK, read["on_the_hand"][0]["target"], read["on_the_hand"][1]["target"], away))

    def test_only_the_bound_node_enters_the_every_frame_set(self):
        read = self.read
        keys = read["keys"]
        problems = []
        root_of_the_first = keys["0"].get("全ての親") or []
        if root_of_the_first != EVERY_FRAME:
            problems.append("the prop whose root is bound carries the root's keys %r, not one on every frame: a node"
                            " that hangs on another model has an answer no source key holds"
                            % (root_of_the_first,))
        toe = keys["1"].get("左つま先") or []
        if toe != EVERY_FRAME:
            problems.append("the prop whose toe is bound carries the toe's keys %r, not one on every frame"
                            % (toe,))
        root_of_the_second = keys["1"].get("全ての親") or []
        if root_of_the_second != [0]:
            problems.append("the second prop's root carries the keys %r while the source motion holds one at frame 0:"
                            " a bone no binding reaches keeps its own keys" % (root_of_the_second,))
        if "左足首" in keys["1"]:
            problems.append("the second prop carries keys for 左足首 (%r) while neither a binding nor the source"
                            " motion gives it one: the dense set grew past the node that hangs"
                            % (keys["1"]["左足首"],))
        if keys["2"].get("センター") != [0, LAST] or keys["2"].get("上半身") != [LAST]:
            problems.append("the model that hangs on nothing carries %r / %r, not the source motion's own keys"
                            % (keys["2"].get("センター"), keys["2"].get("上半身")))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sboth bound nodes carry %d keys while the other root keeps its one and an unbound bone keeps none"
              % (MARK, len(EVERY_FRAME)))

    def test_the_manifest_names_the_target_each_product_was_folded_from(self):
        read = self.read
        products = read["folded_section"]
        problems = []
        wanted = {0: (3, "左手首"), 1: (3, "右手首"), 2: None}
        for one in products:
            section = one["section"]
            target = wanted[one["product"]]
            if target is None:
                if one["has_the_section"]:
                    problems.append("the product of the model that hangs on nothing carries a fold section (%r):"
                                    " nothing was folded into it" % (section,))
                continue
            if not one["has_the_section"]:
                problems.append("the product of row %d carries no fold section while its keys were folded from %r"
                                % (one["product"], target))
                continue
            if folded_targets(section) != [target]:
                problems.append("the product of row %d names the folded targets %r, not %r: the row says who this"
                                " product no longer depends on"
                                % (one["product"], folded_targets(section), [target]))
        if len(products) == 3 and products[0]["section"] == products[1]["section"]:
            problems.append("the two folded products name the same target %r: one bake's two rows folded into one"
                            " place" % (products[0]["section"],))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe manifest names %r and %r, and the model that hangs on nothing names no fold"
              % (MARK, folded_targets(products[0]["section"]), folded_targets(products[1]["section"])))

    def test_the_product_carries_no_trace_of_the_edge_and_the_pmx_is_unchanged(self):
        read = self.read
        problems = []
        if read.get("pmx_unchanged") is not True:
            problems.append("the two PMX files did not keep their bytes across the bake: the delivered model must be"
                            " the one that went in")
        for one in read["folded_section"]:
            if one["names_outside_the_model"]:
                problems.append("the product of row %d carries keys named %r, which are no bones of its own model:"
                                " the edge leaked into the product's bytes"
                                % (one["product"], one["names_outside_the_model"][:4]))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%sthe PMX kept its bytes and every key of every product names a bone of that product's own model"
              % MARK)


class TheSamePropWithoutTheBindingFoldsNothingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.read = plain()

    def test_the_unbound_product_names_no_fold_and_keeps_the_nodes_own_keys(self):
        read = self.read
        problems = []
        if read.get("ok") is not True:
            problems.append("the bake landed nothing: %r" % (read.get("problem"),))
        if read.get("has_the_section"):
            problems.append("the product of the unbound prop carries a fold section (%r) while nothing hangs on"
                            " anything in that scene" % (read.get("section"),))
        keys = read["keys"]
        if keys.get("全ての親") != [0]:
            problems.append("the unbound product's root carries the keys %r, not the source motion's one"
                            % (keys.get("全ての親"),))
        if "左つま先" in keys:
            problems.append("the unbound product carries keys for 左つま先 (%r) while no binding reaches it"
                            % (keys["左つま先"],))
        self.assertEqual(problems, [], "\n".join(problems))
        print("%swithout the binding the same prop's manifest names no fold and its 左つま先 carries no key, while"
              " the folded one carries one on every frame and the manifest names the target" % MARK)


if __name__ == "__main__":
    unittest.main(verbosity=2)
