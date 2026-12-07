#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：烘焙走的是导出预览那一份世界，别的模型的刚体因此撞得进产物。

一份两份模型的场景（collision-pair 这一对，静置摆放时它们的盒子就叠在一起），在同一帧上把烘焙产物的骨值读回来，与
导出预览的骨值比：逐格都落在浮点往返的噪声里。同一对里先把第一份单独烘一遍——两份产物在同一根骨上分开了，说明另一份
的刚体真的动了它，跨模型接触不是猜的；底座那一格（单模型、静止姿态）继续绿。产物自己说出它的世界：manifest 的
world.models 与答案里的 world_models / world_rigid_bodies 两格都对得上资产、读数与产物本身。

一次进程只开一份文档：每一臂都在自己的进程里建它那一份场景，产物读回来时物理关着，读的是产物自己的键。
"""
import copy
import importlib.util
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                                 # noqa: E402
from control_port_support import run_code, wait_for_the_export  # noqa: E402
from tools.common.hashing import sha256_bytes                   # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t156-the-bake-collides-against-the-whole-scene")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PROFILES = os.path.join(ROOT, "profiles")
STRICT_PARSER = os.path.join(ROOT, "tools", "pmx", "pmx_strict_parser.py")
MARK = "[T156] "
#   A baked key is float bytes and a world matrix is recomputed from it, so the two sides agree within the round
#   trip's noise, never byte for byte: the widest cell gap a correct run leaves is around 1.5e-7.
TOLERANCE = 1e-5
FRAME = 30

#: 互撞的那一对：静置摆放时两份模型的盒子就叠在一起，于是没有摆放算子也撞得上。
PAIR = ("collision-pair", "collision-pair.b")
PAIR_MOTION = "collision-pair"
#: 单模型、静止姿态那一格：动作只在帧 0 有键，整段动作一个字节都不动，动的只有物理（钟摆被重力甩起来）。
STILL = "pendulum-tilt"

CALLS = """
import json
import os

import mmdm


def call(_operator, **params):
    try:
        return {"ok": True, "data": mmdm.invoke_operator(_operator, **params).get("data"), "error": ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def bones(output):
    written = call("dump_bones", output=output)
    rows = {}
    if not written["ok"]:
        return rows, written
    with open(output, "r", encoding="utf-8") as handle:
        for line in handle:
            one = json.loads(line)
            rows[one["bone"]] = one["m"]
    return rows, written
"""

SCENE = CALLS + """
out = {"new": call("new_project"), "zero": call("set_frame", frame=0)}
for row, path in __MODELS__:
    out["add%d" % row] = call("add_model", path=path)
    out["row%d" % row] = call("select_row", row="model:%d" % row)
    out["motion%d" % row] = call("open_motion", path=__MOTION__)
out["state"] = call("state")
out["timeline"] = call("timeline")
out["frame"] = call("set_frame", frame=__FRAME__)
out["previews"] = {}
for row, name in __PREVIEWS__:
    out["pick_%s" % name] = call("select_row", row="model:%d" % row)
    out["previews"][name], out["dump_%s" % name] = bones(
        os.path.join(__PREVIEW_HOME__, "preview-%s.jsonl" % name))
out["bake"] = call("export_baked_vmd", paths=[__PRODUCT__], models=[__WRITTEN__],
                   first_frame=__FIRST__, last_frame=__LAST__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

BAKE = CALLS + """
out = {"bake": call("export_baked_vmd", paths=[__PRODUCT__], models=[__WRITTEN__],
                    first_frame=__FIRST__, last_frame=__LAST__)}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

READ_BACK = CALLS + """
def read(model_path, product, output):
    out = {"new": call("new_project"), "physics": call("switch_physics", on=False),
           "add": call("add_model", path=model_path), "row": call("select_row", row="model:0")}
    out["zero"] = call("set_frame", frame=__FIRST__)
    out["open"] = call("open_motion", path=product)
    out["first"], out["first_dump"] = bones(output + ".first")
    out["at_frame"] = call("set_frame", frame=__FRAME__)
    out["bones"], out["dump"] = bones(output)
    return out


out = {}
for name, model_path, product, output in __READS__:
    out[name] = read(model_path, product, output)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def a_script(text, **values):
    body = text.replace("__MARK__", repr(MARK)).replace("__FRAME__", str(FRAME))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def fold(text, limit=1200):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading: %s" % (what, fold(json.dumps(answer))))


def refused(reading, *keys):
    held = reading
    for key in keys:
        if not isinstance(held, dict) or key not in held:
            return "%s is missing" % ".".join(keys)
        held = held[key]
    if isinstance(held, dict) and held.get("ok") is False:
        return "%s refused: %s" % (".".join(keys), held.get("error") or held.get("text"))
    return None


def gap(one, other):
    return max(abs(a - b) for a, b in zip(one, other))


def a_place(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def rounded(place):
    return [round(value, 6) for value in place]


def sha256_of_file(path):
    with open(path, "rb") as handle:
        return sha256_bytes(handle.read())


def load_strict_parser():
    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx_t156", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["mmdm_strict_pmx_t156"] = module
    spec.loader.exec_module(module)
    return module


def asset_facts(stem):
    """资产自己说的：模型名、骨数、刚体数、关节数。"""
    path = os.path.join(FIXTURES, stem + ".pmx")
    with open(path, "rb") as handle:
        parsed = load_strict_parser().parse(handle.read(), stem + ".pmx")
    if not parsed.ok:
        raise AssertionError("%s does not parse strictly: %s" % (path, parsed.errors[:2]))
    return {"file": path, "name": parsed.extra.get("model_name", ""),
            "bones": parsed.counts.get("bones", -1),
            "rigid_bodies": parsed.counts.get("rigid_bodies", -1),
            "joints": parsed.counts.get("joints", -1)}


def one_arm(label, models, motion, first, last, products):
    """一份场景在它自己的进程里走一趟：读导出预览，一份一份地烘，再各自读回来。"""
    home = os.path.join(TMP, label)
    os.makedirs(home, exist_ok=True)
    for product in products.values():
        for stale in (product, product[: -len(".vmd")] + ".manifest.json"):
            if os.path.isfile(stale):
                os.remove(stale)
    arm = {"progress": {}, "manifests": {}, "products": {}}
    rows = [(index, os.path.join(FIXTURES, stem + ".pmx")) for index, stem in enumerate(models)]
    previews = [(index, stem) for index, stem in enumerate(models)]
    host = PortOnAHostWithNoWindow(label="t156-" + label)
    try:
        arm["scene"] = ran(host, a_script(SCENE, MODELS=rows, MOTION=motion, PREVIEWS=previews,
                                          PREVIEW_HOME=home, PRODUCT=products[models[0]],
                                          WRITTEN="#" + str(models.index(models[0]) + 1),
                                          FIRST=first, LAST=last),
                           "the %s scene" % label)
        arm["progress"][models[0]] = wait_for_the_export(host.port)
        for stem in models[1:]:
            arm["scene"]["bake_" + stem] = ran(
                host, a_script(BAKE, PRODUCT=products[stem], WRITTEN="#" + str(models.index(stem) + 1),
                               FIRST=first, LAST=last), "the %s bake of %r" % (label, stem))
            arm["progress"][stem] = wait_for_the_export(host.port)
        reads = [(stem, os.path.join(FIXTURES, stem + ".pmx"), products[stem],
                  os.path.join(home, "product-" + stem + ".jsonl")) for stem in models]
        arm["read_back"] = ran(host, a_script(READ_BACK, READS=reads, FIRST=first), "the %s read back" % label)
    finally:
        host.close()
    for stem, product in products.items():
        with open(product[: -len(".vmd")] + ".manifest.json", encoding="utf-8") as handle:
            arm["manifests"][stem] = json.load(handle)
        arm["products"][stem] = {"path": product, "sha256": sha256_of_file(product)}
    return arm


def the_arms():
    if "arms" in _ARMS:
        return _ARMS["arms"]
    os.makedirs(TMP, exist_ok=True)
    facts = {stem: asset_facts(stem) for stem in PAIR + (STILL,)}
    motion = os.path.join(FIXTURES, PAIR_MOTION + ".vmd")
    arms = {"facts": facts}
    arms["scene"] = one_arm("the-pair", PAIR, motion, 0, FRAME,
                            {PAIR[0]: os.path.join(TMP, "the-pair", "baked-a.vmd"),
                             PAIR[1]: os.path.join(TMP, "the-pair", "baked-b.vmd")})
    arms["alone"] = one_arm("the-first-one-alone", (PAIR[0],), motion, 0, FRAME,
                            {PAIR[0]: os.path.join(TMP, "the-first-one-alone", "baked-a.vmd")})
    arms["still"] = one_arm("one-model-at-rest", (STILL,), os.path.join(FIXTURES, STILL + ".vmd"), 0, FRAME,
                            {STILL: os.path.join(TMP, "one-model-at-rest", "baked.vmd")})
    _ARMS["arms"] = arms
    return arms


_ARMS = {}


def bones_of(arm, stem, where="bones"):
    return ((arm.get("read_back") or {}).get(stem) or {}).get(where) or {}


def agreement_problems(arm, stem, side):
    """同一帧上，产物与导出预览的同一根骨逐格都落在浮点往返的噪声里。"""
    problems = []
    preview = (arm["scene"].get("previews") or {}).get(stem) or {}
    baked = bones_of(arm, stem)
    if not preview or not baked:
        return ["%s: the export preview carries %d bone(s) at frame %d and the product %d"
                % (side, len(preview), FRAME, len(baked))]
    if sorted(preview) != sorted(baked):
        problems.append("%s: the preview and the product name different bones at frame %d: %r vs %r"
                        % (side, FRAME, sorted(baked), sorted(preview)))
    for bone in sorted(set(preview) & set(baked)):
        where = gap(preview[bone], baked[bone])
        if where > TOLERANCE:
            problems.append("%s: bone %r at frame %d stands %.9g away from the world matrix the export preview gives"
                            " it (its position %r against the preview's %r)"
                            % (side, bone, FRAME, where, rounded(a_place(baked[bone])),
                               rounded(a_place(preview[bone]))))
    return problems


def collision_problems(arms):
    """这一对真的撞上：第一份单独烘与它在场景里烘，某一根骨必须分开，而分开只可能来自另一份的刚体。"""
    problems = []
    scene = (arms["scene"].get("read_back") or {}).get(PAIR[0]) or {}
    alone = (arms["alone"].get("read_back") or {}).get(PAIR[0]) or {}
    for reading, side in ((scene, "the pair's product"), (alone, "the alone product")):
        if refused(reading, "open"):
            return ["%s could not be read back: %s" % (side, refused(reading, "open"))]
    in_scene = scene.get("bones") or {}
    by_itself = alone.get("bones") or {}
    if sorted(in_scene) != sorted(by_itself):
        return ["the same model read back two ways carries different bones: %r vs %r"
                % (sorted(in_scene), sorted(by_itself))]
    widest = 0.0
    where = ""
    for bone in sorted(in_scene):
        apart = gap(in_scene[bone], by_itself[bone])
        if apart > widest:
            widest, where = apart, bone
    arms["widest_apart"] = {"bone": where, "gap": widest, "preview": 0.0}
    if widest <= TOLERANCE:
        problems.append("baking %r alone and baking it beside %r produce the same pose (widest cell gap %.9g):"
                        " these two models never collide, so an agreement between the bake and the preview would be"
                        " green for the wrong reason" % (PAIR[0], PAIR[1], widest))
        return problems
    preview_scene = (arms["scene"]["scene"].get("previews") or {}).get(PAIR[0]) or {}
    preview_alone = (arms["alone"]["scene"].get("previews") or {}).get(PAIR[0]) or {}
    apart = gap(preview_scene[where], preview_alone[where])
    arms["widest_apart"]["preview"] = apart
    if apart <= TOLERANCE:
        problems.append("the two export previews put bone %r in the same place (widest cell gap %.9g) while the two"
                        " products part on it: the preview side did not see the other model at all"
                        % (where, apart))
    return problems


def answer_and_manifest_problems(arms):
    """答案的两格与 manifest 的 world 那一组说的是同一件事，而那一件事等于资产与读数。"""
    problems = []
    facts = arms["facts"]
    wanted_bodies = sum(facts[stem]["rigid_bodies"] for stem in PAIR)
    for stem in PAIR:
        cells = (arms["scene"].get("progress") or {}).get(stem) or {}
        if cells.get("ok") is not True or cells.get("finished") is not True:
            problems.append("the bake of %r never landed a product: %s" % (stem, fold(str(cells.get("problem")))))
            continue
        if cells.get("world_models") != len(PAIR):
            problems.append("the answer of the bake of %r reports world_models=%r, while the scene it baked in"
                            " carries %d model(s)" % (stem, cells.get("world_models"), len(PAIR)))
        if cells.get("world_rigid_bodies") != wanted_bodies:
            problems.append("the answer of the bake of %r reports world_rigid_bodies=%r, while the assets of the"
                            " scene carry %d rigid bod(ies) (%s)"
                            % (stem, cells.get("world_rigid_bodies"), wanted_bodies,
                               " + ".join(str(facts[one]["rigid_bodies"]) for one in PAIR)))
    if problems:
        return problems
    state = (arms["scene"]["scene"].get("state") or {}).get("data") or {}
    timeline = (arms["scene"]["scene"].get("timeline") or {}).get("data") or {}
    for stem in PAIR:
        manifest = (arms["scene"].get("manifests") or {}).get(stem) or {}
        rows = (manifest.get("world") or {}).get("models") or []
        if not rows:
            problems.append("the manifest of the bake of %r carries no world.models at all: the product does not say"
                            " which models made the world it was baked in" % stem)
            continue
        if len(rows) != len(PAIR):
            problems.append("the manifest of the bake of %r names %d model(s), while that world carried %d"
                            % (stem, len(rows), len(PAIR)))
        numbers = [row.get("model") for row in rows]
        if numbers != [1, 2]:
            problems.append("the manifest of the bake of %r names the model numbers %r, not the [1, 2] this scene's"
                            " own readings report" % (stem, numbers))
        for row, one in zip(sorted(rows, key=lambda entry: entry.get("model") or 0), PAIR):
            fact = facts[one]
            for cell, wanted in (("name", fact["name"]), ("bones", fact["bones"]),
                                 ("rigid_bodies", fact["rigid_bodies"]), ("joints", fact["joints"])):
                if row.get(cell) != wanted:
                    problems.append("the manifest of the bake of %r records %s=%r for model #%r, while %s says %r"
                                    % (stem, cell, row.get(cell), row.get("model"), os.path.basename(fact["file"]),
                                       wanted))
        inputs = manifest.get("physics_inputs") or {}
        for cell, wanted, why in (("profile_name", state.get("profile"), "the profile this session runs"),
                                  ("gravity", state.get("gravity"), "the gravity this document stands on"),
                                  ("substeps", state.get("substeps"), "the substeps this session runs"),
                                  ("start_frame", timeline.get("start_frame"), "the frame this session starts at")):
            if inputs.get(cell) != wanted:
                problems.append("the manifest of the bake of %r records physics_inputs.%s=%r, while %s is %r"
                                % (stem, cell, inputs.get(cell), why, wanted))
        problems += profile_digest_problems(stem, inputs)
    return problems


def profile_digest_problems(stem, inputs):
    digest = str(inputs.get("profile_sha256") or "")
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        return ["the manifest of the bake of %r records physics_inputs.profile_sha256=%r, which is not a sha256"
                % (stem, digest)]
    if inputs.get("profile_source") != "file":
        return []
    path = os.path.join(PROFILES, str(inputs.get("profile_name")) + ".json")
    if not os.path.isfile(path):
        return ["the manifest of the bake of %r says its profile came from a file, and %s is not that file"
                % (stem, path)]
    actual = sha256_of_file(path)
    if digest != actual:
        return ["the manifest of the bake of %r records profile_sha256=%r, while %s hashes to %r"
                % (stem, digest, path, actual)]
    return []


def still_problems(arms):
    """单模型、静止姿态那一格：动作自己一个字节都不动，动的只有物理，两边照旧一致。"""
    problems = agreement_problems(arms["still"], STILL, "the one model whose action holds one pose")
    read = ((arms["still"].get("read_back") or {}).get(STILL) or {})
    first = read.get("first") or {}
    baked = read.get("bones") or {}
    if not first or not baked:
        return problems + ["the one model at rest: the product read back carries %d bone(s) at frame %d and %d at"
                           " frame %d" % (len(first), 0, len(baked), FRAME)]
    moved = max(gap(first[bone], baked[bone]) for bone in sorted(set(first) & set(baked)))
    arms["still_moved"] = moved
    if moved <= TOLERANCE:
        problems.append("the one model at rest: the product's frame %d is its frame %d (widest cell gap %.9g), so the"
                        " physics moved nothing and the agreement proves nothing" % (FRAME, 0, moved))
    return problems


class TheBakeWalksTheSceneTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = the_arms()

    def test_the_pair_really_collides_before_anything_is_compared(self):
        problems = collision_problems(self.arms)
        self.assertEqual(problems, [], "\n".join(problems))
        apart = self.arms["widest_apart"]
        print(MARK + "%r baked alone against baked beside %r: bone %r stands %.6g apart (the export previews part by"
              " %.6g)" % (PAIR[0], PAIR[1], apart["bone"], apart["gap"], apart["preview"]))

    def test_both_products_stand_where_the_export_preview_stands(self):
        problems = []
        for stem in PAIR:
            problems += agreement_problems(self.arms["scene"], stem, "the product of %r" % stem)
        self.assertEqual(problems, [], "\n".join(problems))
        for stem in PAIR:
            preview = (self.arms["scene"]["scene"].get("previews") or {}).get(stem) or {}
            baked = bones_of(self.arms["scene"], stem)
            widest = max(gap(preview[bone], baked[bone]) for bone in sorted(preview))
            print(MARK + "%r frame %d: %d bone(s), widest gap to the export preview %.9g, product sha256 %s"
                  % (stem, FRAME, len(baked), widest, (self.arms["scene"]["products"][stem]["sha256"])[:16]))

    def test_the_answer_and_the_manifest_name_the_world_it_was_baked_in(self):
        problems = answer_and_manifest_problems(self.arms)
        self.assertEqual(problems, [], "\n".join(problems))
        cells = (self.arms["scene"]["progress"] or {}).get(PAIR[0]) or {}
        rows = (((self.arms["scene"]["manifests"] or {}).get(PAIR[0]) or {}).get("world") or {}).get("models") or []
        print(MARK + "the answer says world_models=%r world_rigid_bodies=%r and the manifest names %s"
              % (cells.get("world_models"), cells.get("world_rigid_bodies"),
                 [(row.get("model"), row.get("name"), row.get("bones"), row.get("rigid_bodies"), row.get("joints"))
                  for row in rows]))

    def test_one_model_at_rest_still_agrees(self):
        problems = still_problems(self.arms)
        self.assertEqual(problems, [], "\n".join(problems))
        print(MARK + "%r: the action holds one pose and the physics moved the product to frame %d (widest cell gap"
              " to its own frame 0 %.6g); it stands where the export preview stands"
              % (STILL, FRAME, self.arms["still_moved"]))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数：换掉一份产物、或者把世界说小一点，两条都要红并点名。"""

    def setUp(self):
        self.arms = copy.deepcopy(the_arms())
        self.assertEqual(collision_problems(self.arms), [], "the control arm is not green")
        self.assertEqual(answer_and_manifest_problems(self.arms), [], "the control arm is not green")

    def test_a_product_baked_in_a_world_of_one_is_red(self):
        main = (self.arms["scene"]["read_back"] or {}).get(PAIR[0])
        main["bones"] = copy.deepcopy((self.arms["alone"]["read_back"] or {}).get(PAIR[0], {}).get("bones"))
        problems = agreement_problems(self.arms["scene"], PAIR[0], "the product of %r" % PAIR[0])
        self.assertTrue(problems, "a product baked without the other model was accepted")
        self.assertIn(PAIR[0], " ".join(problems))
        print(MARK + "counter-proof (a product baked in a world of one): %s" % problems[0][:220])

    def test_an_answer_that_counts_one_model_is_red(self):
        self.arms["scene"]["progress"][PAIR[0]]["world_models"] = 1
        problems = answer_and_manifest_problems(self.arms)
        self.assertTrue(problems, "an answer that says the world carried one model was accepted")
        self.assertIn("world_models", " ".join(problems))
        print(MARK + "counter-proof (the answer counts one model): %s" % problems[0][:220])

    def test_a_manifest_that_misses_a_model_is_red(self):
        world = self.arms["scene"]["manifests"][PAIR[0]]["world"]
        world["models"] = world["models"][:1]
        problems = answer_and_manifest_problems(self.arms)
        self.assertTrue(problems, "a manifest that names one model of a two-model world was accepted")
        self.assertIn("names 1 model", " ".join(problems))
        print(MARK + "counter-proof (the manifest misses a model): %s" % problems[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
