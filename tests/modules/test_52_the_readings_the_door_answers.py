#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import operator_call_support                              # noqa: E402
import tmp_root                                           # noqa: E402
from control_port_support import run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t432-the-readings-the-door-answers")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
MARK = "T432 "
CALLS = operator_call_support.prelude() + '''
import json
import mmdm


def asked(the_name, **params):
    answer = call(the_name, **params)
    return {"ok": answer["ok"], "data": answer["data"], "refusal": answer["error"] or ""}


def cells():
    state = call("state")["data"]
    look = call("_appearance")["data"]
    return {"edit": state["edit_identity"], "history": state["history_checkpoint_identity"],
            "view": look["view_key"], "depth": state["undo_depth"], "frame": state["frame"]}


def say(payload):
    print(__MARK__ + json.dumps(payload))
'''


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


class Host(object):
    """一台无窗口宿主：一次请求一段脚本，于是每段脚本都是自己那一层最外层作用域。"""

    def __init__(self, label):
        self.port = PortOnAHostWithNoWindow(label=label)

    def run(self, code, what):
        answer = run_code(self.port.port, "import mmdm\n" + code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
        return answer

    def arm(self, script, what):
        answer = self.run(script, what)
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                return json.loads(line[len(MARK):])
        raise AssertionError("the script printed no %s line: %s" % (MARK, fold(json.dumps(answer))))

    def close(self):
        self.port.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


def script(body):
    return CALLS.replace("__MARK__", repr(MARK)) + body


BUILD = '''
asked("new_project")
asked("new_project")
asked("add_model", path=__CHAIN__)
asked("select_row", row="model:0")
'''

STORE_FIRST = script('''
asked("state")
asked("row_model")
first = asked("_derived_store")
second = asked("_derived_store")
say({"first": first, "second": second})
''')
STORE_CAP = script('''
say({"cap": asked("_derived_store_budget", bytes=__HELD__)})
''')
STORE_AFTER = script('''
after = asked("_derived_store")
back = asked("_derived_store_budget", bytes=__DEFAULT__)
say({"after": after, "back": back})
''')

WORLD_OPEN = script('''
fresh = asked("_world_diagnostics")
asked("new_project")
asked("new_project")
asked("add_model", path=__CHAIN__)
stood = asked("_world_diagnostics")
asked("set_preview", name="real-time")
nothing = asked("reset_physics")
asked("set_preview", name="export")
say({"fresh": fresh, "stood": stood, "nothing": nothing})
''')
WORLD_WALK = script('''
asked("set_frame", frame=10)
tenth = asked("_world_diagnostics")
in_export = asked("reset_physics")
asked("set_frame", frame=5)
rewound = asked("_world_diagnostics")
refused = asked("set_frame", frame=-1)
say({"tenth": tenth, "in_export": in_export, "rewound": rewound, "refused": refused, "standing": cells()})
''')
WORLD_FILL = script('''
asked("state")
asked("row_model")
say({"store": asked("_derived_store")})
''')
WORLD_CAP = script('''
say({"cap": asked("_derived_store_budget", bytes=1)})
''')
WORLD_SETTLED = script('''
say({"settled": asked("_derived_store"), "back": asked("_derived_store_budget", bytes=__DEFAULT__)})
''')
WORLD_REAL_TIME = script('''
asked("set_preview", name="real-time")
asked("set_frame", frame=11)
reset = asked("reset_physics")
dropped = asked("_world_diagnostics")
second_reset = asked("reset_physics")
after_second = asked("_world_diagnostics")
went = asked("set_frame", frame=11)
rebuilt = asked("_world_diagnostics")
asked("set_frame", frame=11)
hit = asked("_world_diagnostics")
asked("step_frame", frames=1)
stepped = asked("_world_diagnostics")
say({"reset": reset, "dropped": dropped, "second_reset": second_reset, "after_second": after_second,
     "went": went, "rebuilt": rebuilt, "hit": hit, "stepped": stepped, "standing": cells()})
''')

EDITS = script('''
report = []


def written(the_name, **params):
    before = cells()
    answer = asked(the_name, **params)
    after = cells()
    report.append({"name": the_name, "ok": answer["ok"], "refusal": answer["refusal"],
                   "edit_moved": before["edit"] != after["edit"],
                   "history_same": before["history"] == after["history"],
                   "view_moved": before["view"] != after["view"]})
    return answer


def refused(the_name, **params):
    before = cells()
    answer = asked(the_name, **params)
    after = cells()
    report.append({"name": the_name, "refused": not answer["ok"], "ok": answer["ok"],
                   "refusal": answer["refusal"], "edit_same": before["edit"] == after["edit"]})
    return answer


asked("new_project")
asked("add_model", path=__CHAIN__)
asked("select_row", row="model:0")
refused("motion_set_key", name="no-such-bone", frame=10, translation=[0, 0, 0])
bone = ""
morph = ""
for refusal in [item["refusal"] for item in report if item["name"] == "motion_set_key"]:
    head = refusal.split("bones: '")
    if len(head) > 1:
        bone = head[1].split("'")[0]
refused("motion_set_morph_key", morph="no-such-morph", frame=20, weight=0.5)
for refusal in [item["refusal"] for item in report if item["name"] == "motion_set_morph_key"]:
    head = refusal.split("morph(s): '")
    if len(head) > 1:
        morph = head[1].split("'")[0]
refused("set_profile", profile="no-such-profile")
refused("camera_delete_key", frame=99)
written("motion_set_key", name=bone, frame=10, translation=[1, 2, 3], rotation=[0, 0, 0, 1])
written("motion_set_key", name=bone, frame=10, interpolation={"rotation": [10, 20, 30, 40]})
written("keypose", bone=bone, frame=11)
written("camera_set_key", frame=30, look_at=[0, 10, 0], rotation=[0, 0, 0, 1], distance=-30, fov=30)
written("camera_delete_key", frame=30)
before_the_switch = asked("state")["data"]
written("_switch_physics", on=False)
after_the_switch = asked("state")["data"]
written("set_profile", profile="stable")
written("motion_set_morph_key", morph=morph, frame=20, weight=0.5)
asked("push_checkpoint")
written("motion_delete_key", name=bone, frame=10)
asked("_select_key", row="morph:0", frame=20)
written("_delete_key")
written("motion_set_morph_key", morph=morph, frame=20, weight=0.5)
written("motion_delete_morph_key", morph=morph, frame=20)
say({"report": report, "bone": bone, "morph": morph, "physics": [before_the_switch["physics"],
     after_the_switch["physics"]], "profiles": [before_the_switch["profile"], after_the_switch["profile"]]})
''')

DIGEST = script('''
asked("new_project")
fresh = cells()
timeline = asked("timeline")["data"]
edit = asked("digest", scope="edit_data")
again = asked("digest", scope="edit_data")
batch = asked("digest", scope="viewport_batch")
asked("new_project")
asked("set_start_frame", frame=10)
opened = asked("timeline")["data"]
say({"fresh": fresh, "timeline": timeline, "edit": edit, "again": again, "batch": batch, "opened": opened})
''')

_ARMS = {}


def an_arm(name, build):
    if name not in _ARMS:
        _ARMS[name] = build()
    return _ARMS[name]


def the_store_arm():
    def build():
        with Host("t432-the-store-account") as host:
            first = host.arm(STORE_FIRST, "derived_store twice")
            held = first["first"]["data"]["held_bytes"]
            default_budget = first["first"]["data"]["budget_bytes"]
            cap = host.arm(STORE_CAP.replace("__HELD__", str(held)), "a cap on the account")
            after = host.arm(STORE_AFTER.replace("__DEFAULT__", str(default_budget)), "the account again")
        return {"first": first, "cap": cap, "after": after, "held": held}
    return an_arm("store", build)


def the_world_arm():
    def build():
        with Host("t432-the-world-walks") as host:
            first = host.arm(WORLD_OPEN.replace("__CHAIN__", repr(CHAIN)), "the session the world walks")
            walk = host.arm(WORLD_WALK, "the world walked, rewound and refused")
            filled = host.arm(WORLD_FILL, "the cells a cap may drop")
            world_default = filled["store"]["data"]["budget_bytes"]
            cap = host.arm(WORLD_CAP, "a cap of one byte")
            settled = host.arm(WORLD_SETTLED.replace("__DEFAULT__", str(world_default)), "the settled account")
            again = host.arm(WORLD_REAL_TIME, "the real-time preview's reset and the rebuild")
        return {"first": first, "walk": walk, "filled": filled, "cap": cap, "settled": settled, "again": again}
    return an_arm("world", build)


def the_digest_arm():
    def build():
        with Host("t432-the-digest-names-its-scope") as host:
            return host.arm(DIGEST, "the digest and the timeline")
    return an_arm("digest", build)


def the_edit_writes_arm():
    def build():
        with Host("t432-thirteen-write-doors") as host:
            report = host.arm(EDITS.replace("__CHAIN__", repr(CHAIN)), "the thirteen write doors")
        return report
    return an_arm("edits", build)


def numbers(data):
    return isinstance(data, dict) and all(isinstance(data.get(key), int) for key in ("held_bytes", "budget_bytes"))


def store_problems(arm):
    problems = []
    first, second = arm["first"]["first"], arm["first"]["second"]
    for label, answer in (("the first reading", first), ("the second reading", second)):
        if not answer["ok"] or not numbers(answer["data"]):
            problems.append("%s of the store's account did not answer two byte counts: %r"
                            % (label, (answer.get("refusal") or answer.get("data"))))
    if problems:
        return problems
    if first["data"]["held_bytes"] != second["data"]["held_bytes"]:
        problems.append("two readings of the account answered %d and %d byte(s): a reading of the account is not"
                        " supposed to fill or drop a cell"
                        % (first["data"]["held_bytes"], second["data"]["held_bytes"]))
    cap, after = arm["cap"]["cap"], arm["after"]["after"]
    if not cap["ok"] or not numbers(cap["data"]):
        problems.append("the call that named the cap the account already has did not answer the account: %r"
                        % (cap.get("refusal") or cap.get("data"),))
        return problems
    if cap["data"]["budget_bytes"] != arm["held"]:
        problems.append("the cap named %d byte(s) and budget_bytes answered %d: the cap this call names is the"
                        " cap the account answers with" % (arm["held"], cap["data"]["budget_bytes"]))
    if after["data"]["budget_bytes"] != arm["held"]:
        problems.append("after the cap the account answers %d byte(s) where the cap named %d"
                        % (after["data"]["budget_bytes"], arm["held"]))
    if after["data"]["held_bytes"] != first["data"]["held_bytes"]:
        problems.append("a cap a store already stands under changed what it holds: %d byte(s) before, %d after"
                        % (first["data"]["held_bytes"], after["data"]["held_bytes"]))
    return problems


def world_problems(arm):
    problems = []
    first, walk, settled, again = arm["first"], arm["walk"], arm["settled"], arm["again"]
    fresh = first["fresh"]["data"] or {}
    if fresh.get("world_builds") != 0 or fresh.get("steps") != 0:
        problems.append("a session nobody moved holds no world, and this one answers world_builds=%r steps=%r"
                        % (fresh.get("world_builds"), fresh.get("steps")))
    tenth = walk["tenth"]["data"] or {}
    if tenth.get("world_builds") != 1:
        problems.append("the first move built the world %r time(s) where it builds once"
                        % (tenth.get("world_builds"),))
    if not isinstance(tenth.get("steps"), int) or tenth["steps"] <= 0 or tenth.get("substeps", 0) <= 0:
        problems.append("the world walked the segment and took substeps, and this reading answers steps=%r"
                        " substeps=%r" % (tenth.get("steps"), tenth.get("substeps")))
    if walk["standing"]["frame"] != 5:
        problems.append("the rewind put the cursor on %r where it named frame 5" % (walk["standing"]["frame"],))
    if walk["refused"]["ok"]:
        problems.append("a frame before the start frame was accepted")
    if walk["in_export"]["ok"]:
        problems.append("in the export preview reset_physics was answered instead of refused")
    if first["nothing"]["ok"]:
        problems.append("in the real-time preview a store that holds no world was reset instead of refused")
    held = (settled["settled"]["data"] or {}).get("held") or {}
    dropped = (settled["settled"]["data"] or {}).get("dropped") or {}
    stood_world = (arm["filled"].get("store", {}).get("data") or {}).get("held", {}).get("world", 0)
    if stood_world <= 0:
        problems.append("the account of this session carries no world row before the cap, so the cap cannot be told"
                        " from a store that never held one")
    elif held.get("world") != stood_world:
        problems.append("a cap of one byte took the world away: its row answered %r byte(s) where it stood at %r"
                        % (held.get("world"), stood_world))
    if dropped.get("world") != 0:
        problems.append("the world is counted as dropped %r time(s): it is not in the table a cap walks"
                        % (dropped.get("world"),))
    if dropped.get("row_model", 0) <= 0 and dropped.get("state", 0) <= 0:
        problems.append("the same settle dropped nothing of the cells that table names: %r"
                        % (dropped,))
    reset, stepped = again["reset"], again["stepped"]["data"] or {}
    if not reset["ok"]:
        problems.append("in the real-time preview reset_physics threw the world away, and this one answered %r"
                        % (reset.get("refusal"),))
    if again["second_reset"]["ok"]:
        problems.append("a second reset_physics after the real-time world was thrown away was answered instead of refused")
    dropped_now = again["dropped"]["data"] or {}
    after_second = again["after_second"]["data"] or {}
    if any(after_second.get(field) != dropped_now.get(field) for field in ("world_builds", "substeps", "steps")):
        problems.append("the refused second reset changed the account from %r to %r" % (dropped_now, after_second))
    if dropped_now.get("world_builds") != tenth.get("world_builds"):
        problems.append("the store holds no world after the reset, and the build count it dropped reads %r where it"
                        " stood at %r" % (dropped_now.get("world_builds"), tenth.get("world_builds")))
    if dropped_now.get("substeps") != 0:
        problems.append("the account of the world that was dropped went with it, and %r substep(s) stand"
                        % (dropped_now.get("substeps"),))
    if again["standing"]["frame"] != 12:
        problems.append("step_frame moved the cursor to %r where one frame on from 11 is 12"
                        % (again["standing"]["frame"],))
    if not stepped.get("substeps"):
        problems.append("one frame on is one frame of the world, and its account took %r substep(s)"
                        % (stepped.get("substeps"),))
    return problems


def digest_problems(arm):
    problems = []
    edit = arm["edit"]["data"] or {}
    if arm["edit"]["ok"] and edit.get("scope") != "edit_data":
        problems.append("the digest answer names the scope %r where this call asked for edit_data"
                        % (edit.get("scope"),))
    if edit.get("value") != arm["fresh"]["edit"]:
        problems.append("the edit-data digest is %r where the value this session carries answers %r: the digest is"
                        " the identity the value was built with" % (str(edit.get("value"))[:16],
                                                                    str(arm["fresh"]["edit"])[:16]))
    if (arm["again"]["data"] or {}).get("value") != edit.get("value"):
        problems.append("the same value digests to %r and %r on two calls"
                        % (str((arm["again"]["data"] or {}).get("value"))[:16], str(edit.get("value"))[:16]))
    if arm["batch"]["ok"] or not arm["batch"]["refusal"]:
        problems.append("the digest of a batch this layer cannot assemble was answered instead of refused")
    timeline = arm["timeline"] or {}
    if timeline.get("start_frame") != 0 or timeline.get("max_key_frame") != 0:
        problems.append("the timeline of a new project starts at %r and its keys reach %r where a new project stands"
                        " on its start frame" % (timeline.get("start_frame"), timeline.get("max_key_frame")))
    if timeline.get("camera_keys") != 0:
        problems.append("the new project's camera track holds %r key(s)" % (timeline.get("camera_keys"),))
    if not isinstance(timeline.get("fps"), int) or timeline["fps"] <= 0:
        problems.append("the timeline answers %r frame(s) per second" % (timeline.get("fps"),))
    opened = arm["opened"] or {}
    if opened.get("start_frame") != 10 or opened.get("max_key_frame") != 10:
        problems.append("the session this call opened starts at frame 10 and carries no key, so its keys reach that"
                        " same frame, and the timeline answers start_frame=%r max_key_frame=%r"
                        % (opened.get("start_frame"), opened.get("max_key_frame")))
    return problems


def edit_problems(arm):
    problems = []
    report = arm["report"]
    if not arm["bone"] or not arm["morph"]:
        problems.append("the two refusals listed neither a bone nor a morph (%r, %r): the calls below name them out of"
                        " those lists" % (arm["bone"], arm["morph"]))
    for item in report:
        if "refused" in item:
            if not item["refused"]:
                problems.append("%r was answered yes where this run names a name the value does not carry" % (item["name"],))
            if not item["edit_same"]:
                problems.append("a refused %r moved the edit data" % (item["name"],))
            continue
        if not item["ok"]:
            problems.append("%r was refused: %r" % (item["name"], item["refusal"]))
            continue
        if not item["edit_moved"]:
            problems.append("%r ran and moved no cell of the edit data" % (item["name"],))
        if not item["history_same"]:
            problems.append("%r wrote a cell of the history itself" % (item["name"],))
        if item["view_moved"]:
            problems.append("%r moved the view's picture key where its face says the view is not written" % (item["name"],))
    if arm["physics"][0] is not True or arm["physics"][1] is not False:
        problems.append("_switch_physics off left the document's physics cell at %r -> %r" % tuple(arm["physics"]))
    return problems


class TheReadingsTheDoorAnswersTest(unittest.TestCase):

    def test_the_store_account_names_the_store(self):
        arm = the_store_arm()
        problems = store_problems(arm)
        print("[T432] store: held=%r budget=%r frames=%r" % (arm["first"]["first"]["data"]["held_bytes"],
                                                             arm["first"]["first"]["data"]["budget_bytes"],
                                                             arm["first"]["first"]["data"]["frames_held"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_digest_names_the_scope_it_was_asked_for(self):
        arm = the_digest_arm()
        problems = digest_problems(arm)
        print("[T432] digest: %r over scope %r; timeline %r"
              % (str((arm["edit"]["data"] or {}).get("value"))[:16], (arm["edit"]["data"] or {}).get("scope"),
                 arm["timeline"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_world_is_walked_rewound_and_reset(self):
        arm = the_world_arm()
        problems = world_problems(arm)
        print("[T432] world: tenth=%r rewound=%r rebuilt=%r hit=%r"
              % (arm["walk"]["tenth"]["data"], arm["walk"]["rewound"]["data"], arm["again"]["rebuilt"]["data"],
                 arm["again"]["hit"]["data"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_edit_write_door_lands_its_value(self):
        arm = the_edit_writes_arm()
        problems = edit_problems(arm)
        names = [item["name"] for item in arm["report"] if "refused" not in item]
        print("[T432] edit writes: %d door(s) ran, %d refusal(s)" % (len(names), len(arm["report"]) - len(names)))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
