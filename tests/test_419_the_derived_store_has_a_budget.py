#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17: 派生存储有字节预算，按可重算性淘汰。

What this judges
----------------
一，存储记着自己的账：五类（画面与装配 / 行模型与摘要 / 帧缓存与每帧记名 / 解析过的图 / 世界与快照）各占
   多少字节，合计就是 held_bytes；帧缓存问了几次、答了几次（命中率）也在读数里。
二，超预算按序淘汰：把上限一格一格压下去，每一次只丢下一位的那一类 —— 画面与装配先走，然后行模型与摘要，
   然后帧缓存与每帧记名，然后解析过的图；世界与快照一格不动。
三，世界除非它的投影身份变了永不丢：一路压到上限比世界还小，held_bytes 停在世界那一格上（比上限大），
   世界自己的 rebuilds 不变；写一根带刚体的骨之后它才重建。
四，预算上限下跑两千次编辑：每一次采样的驻留都不超过上限，淘汰次数在长，不随编辑次数长。

This reads only the product's own readings: derived_store 的 held/evicted/asked/answered 与
world_diagnostics 的 rebuilds。

判不了什么
----------
- 不判世界那一步的内部字节（stepper 的内部账不是存储能走的那一份）。
- 不判耗时：一次查询阻塞多久是它的代价，不是它的语义。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                          # noqa: E402
from control_port_support import run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
IK_MODEL = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
TMP = tmp_root.tmp_dir("t418-the-derived-store-has-a-budget")
FRAME = 40
ROD = u"\u68d2"
EDITS = 2000
SAMPLE_EVERY = 200
SMALL_BUDGET = 4096
KINDS = ("picture_and_assembly", "row_model_and_digests", "frames_and_records", "parsed_graphs",
         "world_and_snapshot")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def run(port, code):
    return run_code(port.port, "import mmdm\n" + code)


def ran(answer, what):
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    return answer["result"]


SCRIPT = '''
import json
import mmdm


def call(name, **params):
    return mmdm.invoke_operator(name, **params)


def store():
    return call("derived_store")["data"]


def world():
    return call("world_diagnostics")["data"]


#   一份工程里两模型：先一份带 PMX IK 的（图与解析过的图从它来），再一份带刚体的（世界从它来，
#   它也是当前模型）。四类派生量都在同一份工程里点一遍。
call("new_project")
call("add_model", path=__IK_MODEL__)
call("add_model", path=__MODEL__)
call("open_motion", path=__MOTION__)
call("build_ik_graph", force="on", model="#1")
call("ik_graph", model="#1")
call("switch_physics", on=True)
for frame in (0, __FRAME__, 0, __FRAME__):
    call("set_frame", frame=frame)
call("row_model")
call("digest", scope="viewport_batch", frame="None", start_frame="None", preview="None")
base = store()
base_world = world()
#   三、一格一格把上限压到"下一位那一类刚好不够"：每一次只该丢下一位的那一类。
parsed = base["held"]["parsed_graphs"]
world_bytes = base["held"]["world_and_snapshot"]
step1 = call("derived_store_budget", bytes=base["held_bytes"] - 1)["data"]
step2 = call("derived_store_budget", bytes=step1["held_bytes"] - 1)["data"]
step3 = call("derived_store_budget", bytes=parsed + world_bytes)["data"]
step4 = call("derived_store_budget", bytes=world_bytes - 1)["data"]
budget_world = world()
#   四、写一根带刚体的骨：世界的投影身份变了，它才重建。
call("motion_set_key", bone=__ROD__, frame=__FRAME__, translation="0.05,0,0")
call("set_frame", frame=__FRAME__)
rod_world = world()
#   五、预算上限下跑两千次编辑：采样驻留与淘汰次数。
call("derived_store_budget", bytes=__SMALL_BUDGET__)
samples = []
for at in range(__EDITS__):
    call("motion_set_key", bone=__ROD__, frame=__FRAME__, translation="%d,0,0" % (at % 7))
    if at % __SAMPLE_EVERY__ == 0:
        call("row_model")
        call("digest", scope="viewport_batch", frame="None", start_frame="None", preview="None")
        samples.append(store())
result = {
    "base": base,
    "base_world": base_world,
    "step1": step1,
    "step2": step2,
    "step3": step3,
    "step4": step4,
    "budget_world": budget_world,
    "rod_world": rod_world,
    "smalls": samples,
    "small_budget": __SMALL_BUDGET__,
    "edits": __EDITS__,
}
'''

CODE = (SCRIPT
        .replace("__FRAME__", str(FRAME))
        .replace("__MODEL__", repr(MODEL))
        .replace("__MOTION__", repr(MOTION))
        .replace("__IK_MODEL__", repr(IK_MODEL))
        .replace("__ROD__", repr(ROD))
        .replace("__SMALL_BUDGET__", str(SMALL_BUDGET))
        .replace("__EDITS__", str(EDITS))
        .replace("__SAMPLE_EVERY__", str(SAMPLE_EVERY)))

_ARM = []


def the_arm():
    if _ARM:
        return _ARM[0]
    os.makedirs(TMP, exist_ok=True)
    port = PortOnAHostWithNoWindow(label="t418-the-derived-store-has-a-budget")
    try:
        arm = ran(run(port, CODE), "the one script")
    finally:
        port.close()
    _ARM.append(arm)
    return arm


def held(reading, kind):
    return ((reading or {}).get("held") or {}).get(kind)


def evicted(reading, kind):
    return ((reading or {}).get("evicted") or {}).get(kind)


def total_problems(arm):
    """一：五类分别记账，合计是 held_bytes；帧缓存的问与答可读。"""
    base = arm["base"] or {}
    out = []
    missing = [kind for kind in KINDS if kind not in (base.get("held") or {})]
    if missing:
        return ["the ledger carries no held cell for %r (it carries %r)" % (missing, base.get("held"))]
    if base.get("held_bytes") != sum(base["held"][kind] for kind in KINDS):
        out.append("held_bytes is %r where the five classes add up to %r"
                   % (base.get("held_bytes"), sum(base["held"][kind] for kind in KINDS)))
    for kind in KINDS:
        if not isinstance(base["held"][kind], int) or base["held"][kind] <= 0:
            out.append("class %r holds %r bytes in a session that built one of each: the ledger does not count it"
                       % (kind, base["held"][kind]))
    asked = base.get("frames_asked") or 0
    answered = base.get("frames_answered") or 0
    if asked <= 0:
        out.append("the frame cache was never asked anything (%r), so no hit rate can be read" % (asked,))
    if answered <= 0:
        out.append("the frame cache never answered a query (%r answered of %r asked)" % (answered, asked))
    if answered > asked:
        out.append("the frame cache answered %r of %r queries: more answers than questions" % (answered, asked))
    return out


def order_problems(arm):
    """二：上限压下去，丢的次序就是可重算性次序。"""
    base, step1, step2, step3, step4 = (arm["base"], arm["step1"], arm["step2"], arm["step3"], arm["step4"])
    out = []
    if not held(base, "picture_and_assembly"):
        out.append("the picture and assembly hold no bytes before the budget is pressed: there is nothing to evict")
    if held(step1, "picture_and_assembly") != 0:
        out.append("after the cap fell below the held total the picture and assembly still hold %r bytes (the first"
                   " class a budget drops)" % (held(step1, "picture_and_assembly"),))
    for kind in KINDS[1:]:
        if not (held(step1, kind) or 0) > 0:
            out.append("after the picture was dropped %r holds %r bytes: a class that is harder to compute again"
                       " went with it" % (kind, held(step1, kind)))
    if not (evicted(step1, "picture_and_assembly") or 0) > 0:
        out.append("the ledger says nothing was evicted after the picture and assembly were dropped")
    if held(step2, "row_model_and_digests") != 0:
        out.append("the row model and digests still hold %r bytes after the cap fell below their total"
                   % (held(step2, "row_model_and_digests"),))
    for kind in ("frames_and_records", "parsed_graphs", "world_and_snapshot"):
        if not (held(step2, kind) or 0) > 0:
            out.append("after the row model was dropped %r holds %r bytes: a class that is harder to compute again"
                       " went with it" % (kind, held(step2, kind)))
    if held(step3, "frames_and_records") != 0:
        out.append("the frame cache and per-frame records still hold %r bytes after the cap reached the parsed graphs"
                   " and the world" % (held(step3, "frames_and_records"),))
    if (step3 or {}).get("frames_held") or (step3 or {}).get("records_held"):
        out.append("the ledger still holds %r frame(s) and %r record(s) after that class was dropped"
                   % ((step3 or {}).get("frames_held"), (step3 or {}).get("records_held")))
    for kind in ("parsed_graphs", "world_and_snapshot"):
        if not (held(step3, kind) or 0) > 0:
            out.append("after the frames were dropped %r holds %r bytes: a class that is harder to compute again"
                       " went with it" % (kind, held(step3, kind)))
    if held(step4, "parsed_graphs") != 0:
        out.append("the parsed graphs still hold %r bytes after the cap fell below the world"
                   % (held(step4, "parsed_graphs"),))
    for one, name in ((step1, "step1"), (step2, "step2"), (step3, "step3"), (step4, "step4")):
        if one.get("held_bytes") != sum(one["held"][kind] for kind in KINDS):
            out.append("%s: held_bytes %r is not the sum of the five classes (%r)"
                       % (name, one.get("held_bytes"), sum(one["held"][kind] for kind in KINDS)))
    return out


def world_problems(arm):
    """三：世界与快照在预算下永不丢；它的投影身份变了才换。"""
    base_world_bytes = held(arm["base"], "world_and_snapshot")
    out = []
    for name in ("step1", "step2", "step3", "step4"):
        one = arm[name]
        if held(one, "world_and_snapshot") != base_world_bytes:
            out.append("%s: the world and snapshot hold %r bytes where they held %r before the budget moved"
                       % (name, held(one, "world_and_snapshot"), base_world_bytes))
        if evicted(one, "world_and_snapshot") != 0:
            out.append("%s: the ledger dropped %r slot(s) of the world and snapshot; a budget never drops it"
                       % (name, evicted(one, "world_and_snapshot")))
    step4 = arm["step4"] or {}
    if step4.get("held_bytes") != base_world_bytes:
        out.append("with the cap below the world only the world should be left (%r bytes), the store holds %r"
                   % (base_world_bytes, step4.get("held_bytes")))
    if not (step4.get("held_bytes") or 0) > (step4.get("budget_bytes") or 0):
        out.append("the world did not outlive the cap: held %r against a budget of %r"
                   % (step4.get("held_bytes"), step4.get("budget_bytes")))
    if (arm["budget_world"] or {}).get("rebuilds") != (arm["base_world"] or {}).get("rebuilds"):
        out.append("pressing the budget rebuilt the world: rebuilds %r -> %r"
                   % ((arm["base_world"] or {}).get("rebuilds"), (arm["budget_world"] or {}).get("rebuilds")))
    if not (arm["rod_world"] or {}).get("rebuilds", 0) > (arm["budget_world"] or {}).get("rebuilds", 0):
        out.append("a key on a bone a rigid body hangs on did not rebuild the world: rebuilds %r -> %r"
                   % ((arm["budget_world"] or {}).get("rebuilds"), (arm["rod_world"] or {}).get("rebuilds")))
    return out


def long_edit_problems(arm):
    """四：上限下两千次编辑，驻留每次都不超上限，淘汰次数在长。"""
    samples = arm["smalls"] or []
    budget = arm["small_budget"]
    out = []
    if len(samples) < 5:
        return ["the long edit took only %r sample(s) of the ledger (5 were expected)" % (len(samples),)]
    for at, one in enumerate(samples):
        if not (one.get("held_bytes") or 0) <= budget:
            out.append("sample %r of %r: held %r bytes against a budget of %r"
                       % (at, len(samples) - 1, one.get("held_bytes"), budget))
    last = samples[-1]
    if not (evicted(last, "picture_and_assembly") or 0) > 0:
        out.append("two thousand edits under a small budget dropped no picture and assembly at all")
    if not (evicted(last, "row_model_and_digests") or 0) > 0:
        out.append("two thousand edits under a small budget dropped no row model at all")
    return out


def readings(arm):
    print("[T418] base held=%r %r asked=%r answered=%r rate=%r"
          % (arm["base"].get("held_bytes"), arm["base"].get("held"),
             arm["base"].get("frames_asked"), arm["base"].get("frames_answered"),
             arm["base"].get("frame_hit_rate")))
    for name in ("step1", "step2", "step3", "step4"):
        one = arm[name]
        print("[T418] %s budget=%r held=%r %r evicted=%r"
              % (name, one.get("budget_bytes"), one.get("held_bytes"), one.get("held"), one.get("evicted")))
    print("[T418] world rebuilds base=%r budget=%r rod=%r"
          % ((arm["base_world"] or {}).get("rebuilds"), (arm["budget_world"] or {}).get("rebuilds"),
             (arm["rod_world"] or {}).get("rebuilds")))
    print("[T418] long edit budget=%r samples=%r last=%r"
          % (arm["small_budget"], [one.get("held_bytes") for one in arm["smalls"]],
             {key: arm["smalls"][-1].get(key) for key in ("held_bytes", "evicted")}))


class TheDerivedStoreHasABudgetTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()
        readings(cls.arm)

    def test_every_class_is_accounted_and_the_hits_are_readable(self):
        self.assertEqual(total_problems(self.arm), [], "\n".join(total_problems(self.arm)))

    def test_a_budget_drops_the_classes_in_recomputability_order(self):
        self.assertEqual(order_problems(self.arm), [], "\n".join(order_problems(self.arm)))

    def test_the_world_is_never_dropped_by_a_budget(self):
        self.assertEqual(world_problems(self.arm), [], "\n".join(world_problems(self.arm)))

    def test_a_long_edit_stays_inside_the_budget(self):
        self.assertEqual(long_edit_problems(self.arm), [], "\n".join(long_edit_problems(self.arm)))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证：只改判据这一侧的读数，每一条都必须红并点名。"""

    def setUp(self):
        self.assertFalse(total_problems(the_arm()) or order_problems(the_arm()) or world_problems(the_arm())
                         or long_edit_problems(the_arm()), "the control arm is not green")

    def test_a_total_that_is_not_the_sum_of_the_classes_is_red(self):
        arm = dict(the_arm())
        arm["base"] = dict(arm["base"])
        arm["base"]["held_bytes"] = (arm["base"].get("held_bytes") or 0) + 1
        red = total_problems(arm)
        self.assertTrue(red, "a held total that is not the five classes added up was accepted as the ledger")
        self.assertIn("add up", " | ".join(red))
        print("[T418] D: %s" % red[0][:240])

    def test_a_class_that_was_not_counted_is_red(self):
        arm = dict(the_arm())
        arm["base"] = dict(arm["base"])
        arm["base"]["held"] = dict(arm["base"]["held"])
        arm["base"]["held"]["parsed_graphs"] = 0
        red = total_problems(arm)
        self.assertTrue(red, "a class the session built but the ledger left at zero bytes was accepted")
        self.assertIn("does not count it", " | ".join(red))
        print("[T418] E: %s" % red[0][:240])

    def test_the_row_model_going_before_the_picture_is_red(self):
        arm = dict(the_arm())
        arm["step1"] = dict(arm["step1"])
        arm["step1"]["held"] = dict(arm["step1"]["held"])
        arm["step1"]["held"]["picture_and_assembly"] = 7
        arm["step1"]["held"]["row_model_and_digests"] = 0
        red = order_problems(arm)
        self.assertTrue(red, "a row model dropped before the picture was accepted as the recomputability order")
        self.assertIn("picture", " | ".join(red))
        print("[T418] F: %s" % red[0][:240])

    def test_a_world_dropped_by_the_budget_is_red(self):
        arm = dict(the_arm())
        arm["step4"] = dict(arm["step4"])
        arm["step4"]["held"] = dict(arm["step4"]["held"])
        arm["step4"]["held"]["world_and_snapshot"] = 0
        arm["step4"]["evicted"] = dict(arm["step4"]["evicted"])
        arm["step4"]["evicted"]["world_and_snapshot"] = 1
        red = world_problems(arm)
        self.assertTrue(red, "a budget that dropped the world was accepted as keeping it")
        self.assertIn("world", " | ".join(red))
        print("[T418] G: %s" % red[0][:240])

    def test_a_sample_over_the_budget_is_red(self):
        arm = dict(the_arm())
        arm["smalls"] = list(arm["smalls"])
        arm["smalls"][-1] = dict(arm["smalls"][-1])
        arm["smalls"][-1]["held_bytes"] = arm["small_budget"] + 1
        red = long_edit_problems(arm)
        self.assertTrue(red, "a resident over the budget was accepted as bounded")
        self.assertIn("against a budget", " | ".join(red))
        print("[T418] H: %s" % red[0][:240])


if __name__ == "__main__":
    unittest.main()
