#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次烘焙点名好几份模型：走世界的只有一趟，每份模型各自落一份产物；自带动作一份都没有的模型照样烘得出来
（世界会动它）；两份清单长度不等时按名字拒绝。"""
import json
import os
import struct
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                                             # noqa: E402
import tmp_root                                                          # noqa: E402
from control_port_support import run_cli                                 # noqa: E402

TMP = tmp_root.tmp_dir("t157-the-bake-writes-every-model-it-names")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = ("collision-pair", "collision-pair.b")
MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
MARK = "[T157] "
LAST = 12
WALK = LAST + 1
BATCH = (os.path.join(TMP, "a.vmd"), os.path.join(TMP, "b.vmd"))
MOTIONLESS = os.path.join(TMP, "the-motionless-one.vmd")
MISMATCH = os.path.join(TMP, "a-mismatch.vmd")

CALLS = operator_call_support.prelude() + """
import json
import mmdm


def refused(name, **params):
    try:
        mmdm.invoke_operator(name, **params)
        return ""
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return ((held or {}).get("error") if isinstance(held, dict) else None) or str(exc)[:400]


def data_of(name, **params):
    return call(name, **params)["data"] or {}


def a_scene():
    data_of("new_project")
    for index, path in enumerate(__MODELS__):
        last = data_of("add_model", path=path)
        data_of("select_row", row="model:%d" % index)
        data_of("open_motion", path=__MOTION__)
    return last


def wait():
    progress = {}
    for _ in range(200000):
        progress = data_of("export_progress")
        if progress.get("finished"):
            break
    return progress
"""

BATCH_SCRIPT = CALLS + """
a_scene()
answer = data_of("export_baked_vmd", models=["#1", "#2"], paths=__PRODUCTS__, first_frame=0, last_frame=__LAST__)
out = {"answer": answer, "progress": wait()}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

MOTIONLESS_SCRIPT = CALLS + """
def poses_at(product, output):
    data_of("new_project")
    data_of("switch_physics", on=False)
    data_of("add_model", path=__MODELS__[1])
    data_of("select_row", row="model:0")
    data_of("open_motion", path=product)
    rows = {}
    for frame in (0, __LAST__):
        data_of("set_frame", frame=frame)
        written = data_of("dump_bones", output=output + ".%d" % frame)
        if not written:
            continue
        with open(output + ".%d" % frame, encoding="utf-8") as handle:
            rows[frame] = {one["bone"]: one["m"] for one in map(json.loads, handle)}
    return rows


a_scene()
answer = data_of("export_baked_vmd", models=["#2"], paths=[__PRODUCT__], first_frame=0, last_frame=__LAST__)
out = {"answer": answer, "progress": wait()}
out["poses"] = poses_at(__PRODUCT__, __POSES__)
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

MISMATCH_SCRIPT = CALLS + """
a_scene()
out = {"error": refused("export_baked_vmd", models=["#1", "#2"], paths=[__PRODUCT__])}
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def a_script(text, **values):
    body = text.replace("__MODELS__", repr([os.path.join(FIXTURES, stem + ".pmx") for stem in PAIR]))
    body = body.replace("__MOTION__", repr(MOTION)).replace("__MARK__", repr(MARK)).replace("__LAST__", str(LAST))
    for name, value in values.items():
        body = body.replace("__%s__" % name, repr(value))
    return body


def _clear():
    os.makedirs(TMP, exist_ok=True)
    for path in BATCH + (MOTIONLESS, MISMATCH):
        for stale in (path, os.path.splitext(path)[0] + ".manifest.json"):
            if os.path.isfile(stale):
                os.remove(stale)


def run_an_arm(name, script, **values):
    _clear()
    driver = os.path.join(TMP, name + ".py")
    with open(driver, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(a_script(script, **values))
    env = dict(os.environ)
    env["MMDM_EXPORT_PROGRESS"] = "stdout"
    proc = run_cli("python", driver, env=env)
    if proc.returncode != 0:
        raise AssertionError("the %s arm ended on %r: %s" % (name, proc.returncode,
                                                            (proc.stderr or proc.stdout or "")[-1600:]))
    for line in (proc.stdout or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):]), proc.stdout or ""
    raise AssertionError("the %s arm printed no reading line: %s" % (name, (proc.stdout or "")[-1600:]))


def frame_events(stdout):
    """走世界时每一帧那一行：`[PROGRESS] export event=N frame=<i>/<total>`。"""
    found = []
    for line in (stdout or "").splitlines():
        if not line.startswith("[PROGRESS]") or " frame=" not in line:
            continue
        found.append(int(line.split(" frame=")[1].split("/")[0]))
    return found


def stage_events(stdout):
    found = []
    for line in (stdout or "").splitlines():
        if line.startswith("[PROGRESS]") and " stage=" in line:
            found.append(line.split(" stage=")[1].strip())
    return found


def manifest_of(product):
    path = os.path.splitext(product)[0] + ".manifest.json"
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def bone_keys(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:20] != b"Vocaloid Motion Data":
        return None
    return struct.unpack_from("<i", data, 50)[0]


def gap(one, two):
    return max(abs(float(a) - float(b)) for a, b in zip(one, two))


class ABatchWritesEveryModelItNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading, cls.stdout = run_an_arm("batch", BATCH_SCRIPT, PRODUCTS=list(BATCH))

    def test_one_walk_carries_both_products(self):
        walked = frame_events(self.stdout)
        self.assertEqual(walked, list(range(1, WALK + 1)),
                         "the batch reported the frames %r, while one walk of 0..%d is %d frame(s): a second walk"
                         " would report every frame again" % (walked[:8], LAST, WALK))
        stages = stage_events(self.stdout)
        self.assertTrue(any(one.startswith("finalize step=2/2") for one in stages),
                        "the finalize stage never reports the second product: %r" % (stages,))

    def test_every_model_lands_its_own_product_and_manifest(self):
        progress = self.reading["progress"]
        self.assertTrue(progress.get("ok"), "the batch landed nothing: %r" % (progress.get("problem"),))
        self.assertEqual(progress.get("products_wanted"), 2,
                         "the batch was asked for %r products" % (progress.get("products_wanted"),))
        self.assertEqual(progress.get("products_landed"), 2,
                         "the batch landed %r products" % (progress.get("products_landed"),))
        self.assertEqual([one.get("path") for one in progress["products"]], list(BATCH),
                         "the products landed as %r, not one per path in request order"
                         % ([one.get("path") for one in progress["products"]],))
        self.assertEqual([one.get("model_identity") for one in progress["products"]], ["#1", "#2"],
                         "the products name the models %r"
                         % ([one.get("model_identity") for one in progress["products"]],))
        for product in progress["products"]:
            self.assertTrue(os.path.isfile(product["path"]), "no VMD landed at %r" % (product["path"],))
            self.assertTrue(os.path.isfile(product["manifest"]),
                            "no manifest landed at %r" % (product["manifest"],))
            self.assertGreater(bone_keys(product["path"]) or 0, 0, "%r carries no bone key" % (product["path"],))
            self.assertGreater(product["bytes"], 0, "the product of %r reports no bytes" % (product["path"],))
            self.assertEqual(len(product["sha256"]), 64,
                             "%r reports the digest %r" % (product["path"], product["sha256"]))
            world = (manifest_of(product["path"]).get("world") or {}).get("models") or []
            self.assertEqual([row.get("model") for row in world], [1, 2],
                             "the manifest beside %r names the models %r, while the world it was baked in"
                             " carried both" % (product["path"], [row.get("model") for row in world]))
        self.assertEqual(self.reading["answer"].get("models"), ["#1", "#2"],
                         "the started answer names the models %r" % (self.reading["answer"].get("models"),))

    def test_two_products_of_one_walk_are_not_one_file_twice(self):
        first, second = self.reading["progress"]["products"]
        self.assertNotEqual(first["sha256"], second["sha256"],
                            "the two products of one batch are the same bytes: the second model never made it"
                            " into its own product")


class AModelWithNoMotionOfItsOwnStillBakesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading, _stdout = run_an_arm("motionless", MOTIONLESS_SCRIPT, PRODUCT=MOTIONLESS,
                                          POSES=os.path.join(TMP, "poses.jsonl"))

    def test_the_motionless_model_lands_a_product(self):
        progress = self.reading["progress"]
        self.assertTrue(progress.get("ok"),
                        "the motionless model landed nothing: %r" % (progress.get("problem"),))
        self.assertEqual([one.get("model_identity") for one in progress["products"]], ["#2"],
                         "the batch landed %r" % (progress["products"],))
        self.assertTrue(os.path.isfile(MOTIONLESS), "no product landed at %r" % (MOTIONLESS,))

    def test_the_world_moved_it_not_a_motion_it_does_not_have(self):
        poses = self.reading.get("poses") or {}
        first, last = poses.get("0") or {}, poses.get(str(LAST)) or {}
        self.assertTrue(first and last, "the product read back carries %d bone(s) at frame 0 and %d at frame %d"
                        % (len(first), len(last), LAST))
        widest = max(gap(first[bone], last[bone]) for bone in sorted(set(first) & set(last)))
        self.assertGreater(widest, 1e-5,
                           "the product of the motionless model holds one pose (widest cell gap %.9g): nothing"
                           " moved it, so its product proves nothing" % (widest,))
        print("%s motionless: %d bone(s), widest gap between frame 0 and frame %d %.6g"
              % (MARK, len(first), LAST, widest))


class TwoListsThatDisagreeAreRefusedByNameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading, _stdout = run_an_arm("mismatch", MISMATCH_SCRIPT, PRODUCT=MISMATCH)

    def test_the_refusal_states_both_counts_and_writes_nothing(self):
        error = self.reading["error"]
        self.assertTrue(error, "a call naming two models and one path was accepted")
        self.assertIn("2 model(s)", error, "the refusal does not state the model count: %r" % (error,))
        self.assertIn("1 target path(s)", error, "the refusal does not state the path count: %r" % (error,))
        self.assertFalse(os.path.isfile(MISMATCH), "the refused call wrote %r" % (MISMATCH,))
        self.assertFalse(os.path.isfile(os.path.splitext(MISMATCH)[0] + ".manifest.json"),
                         "the refused call wrote a manifest beside %r" % (MISMATCH,))
        print("%s mismatch: %s" % (MARK, error[:200]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
