#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""五族读数从算子调用口问出来的样子：存储的账、检查点带几笔、世界走到哪、摘要与它的作用域、十三个写算子各写了什么。

这五条原先住在进程内的器械里（一台探针一族，直接在会话语义上调）。产品现在就是那一层，而这五件事
——"存储自己报的账"、"一次收尾压下的检查点带几笔"、"世界被走到哪、退到哪、丢掉之后重建成什么样"、
"一个摘要说的是哪一份作用域"、"每一个写编辑数据的算子落地之后哪三格动了"——都答在算子自己的答案里，
于是它们只剩一条路：这里。

每条判据都从算子调用口进（一台无窗口宿主，一次请求是一段脚本、也就是一层最外层作用域），只读答案里
自己那几格与产品写在盘上的东西。反证只改判据这一侧的读数：把某一格换成别处的值、把"动了"说成"没动"、
把一笔说成零笔，判定都必须红并点名。

判不了什么

- 不判视图那一格的根身份：调用口唯一的视图读数是 appearance 的 view_key（画面那把键），它不含
  playing、panels 与候选；"这一调用写了视图"由答案类型保证，这里只在它可见的那一格上读。
- 不判派生存储按格计的建设次数（row_model / rig 各算了几次）：账里只有字节与丢弃次数，没有次数。
- 不判像素：pick 与 render_frame 的像素对来自视口控件那一侧，这里不写那一格。
- 不判墙钟：世界那一族的 elapsed_ms 是计时那一格，判据只读它旁边那几个计数。
- 不判"被删空的 morph 轨真的离开了动作"：轨的条数是进程内的格；这一侧读到的是产品自己说这一笔写了两次
  （deltas=2）与那条轨上已经没有键。
- 不判"这一条读数没有第二次写"这一类由答案类型保证的事：写面在编译期，门只剩 --api-json 那张表。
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

import tmp_root                                           # noqa: E402
from control_port_support import run_code                 # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t432-the-readings-the-door-answers")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")
MARK = "T432 "
DEFAULT_BUDGET = 268435456
CALLS = '''
import json
import mmdm


def call(the_name, **params):
    try:
        answer = mmdm.invoke_operator(the_name, **params)
        return {"ok": True, "data": answer.get("data"), "refusal": ""}
    except BaseException as exc:
        return {"ok": False, "data": None, "refusal": str(exc)[:400]}


def cells():
    state = mmdm.invoke_operator("state")["data"]
    look = mmdm.invoke_operator("appearance")["data"]
    return {"edit": state["edit_identity"], "history": state["history_cell_identity"],
            "view": look["view_key"], "depth": state["undo_depth"], "cursor": state["cursor"]}


def say(payload):
    print(__MARK__ + json.dumps(payload))
'''


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


class Host(object):
    """一台无窗口宿主：一次请求一段脚本，于是每一段脚本都是自己那一层最外层作用域。"""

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
call("new_project")
call("open_session", start=0, end=30)
call("add_model", path=__CHAIN__)
call("select_row", row="model:0")
'''

STORE_FIRST = script('''
call("state")
call("row_model")
first = call("derived_store")
second = call("derived_store")
say({"first": first, "second": second})
''')
STORE_CAP = script('''
say({"cap": call("derived_store_budget", bytes=__HELD__)})
''')
STORE_AFTER = script('''
after = call("derived_store")
back = call("derived_store_budget", bytes=__DEFAULT__)
say({"after": after, "back": back})
''')

ACCOUNT_OPEN = script(BUILD + '''
before = cells()
step = call("push_checkpoint", label="add_model")
say({"before": before, "step": step, "after": cells()})
''')
ACCOUNT_VIEW_ONLY = script('''
call("select_bone", index=0, model="#1")
before = cells()
step = call("push_checkpoint", label="nothing-moved")
say({"before": before, "step": step, "after": cells()})
''')
ACCOUNT_NAMES = script('''
bone = call("motion_set_key", bone="no-such-bone", frame=10, translation="0,0,0")
morph = call("motion_set_morph_key", morph="no-such-morph", frame=20, weight=0.5)
say({"bone": bone["refusal"], "morph": morph["refusal"]})
''')


def a_listed_name(refusal, marker):
    """拒绝那一句自己列出的第一个名字：资产是这棵树里有的，名字从那一句里读，不在这里抄一份。"""
    at = (refusal or "").find(marker)
    if at < 0:
        return ""
    rest = refusal[at + len(marker):]
    return rest.split("'")[0] if "'" in rest else ""
ACCOUNT_KEY = script('''
key = call("motion_set_key", bone=__BONE__, frame=10, translation="1,2,3", rotation="0,0,0,1")
step = call("push_checkpoint", label="motion_set_key")
landed = cells()
undone = call("undo")
back = cells()
say({"key": key, "step": step, "landed": landed, "undone": undone, "back": back})
''')
ACCOUNT_MORPH = script('''
key = call("motion_set_morph_key", morph=__MORPH__, frame=20, weight=0.5)
step = call("push_checkpoint", label="motion_set_morph_key")
rows = call("row_model")["data"]
selected = call("select_key", row="morph:0", frame=20)
deleted = call("delete_key")
taken = call("push_checkpoint", label="delete_key")
after = call("row_model")["data"]
say({"key": key, "step": step, "rows_before": rows["morph_rows"], "selected": selected,
     "deleted": deleted, "taken": taken, "rows_after": after["morph_rows"]})
''')

WORLD_OPEN = script('''
fresh = call("world_diagnostics")
call("new_project")
past_the_end = call("set_frame", frame=10)
call("open_session", start=0, end=30)
call("add_model", path=__CHAIN__)
stood = call("world_diagnostics")
call("set_preview", name="real-time")
nothing = call("reset_physics")
call("set_preview", name="export")
say({"fresh": fresh, "past_the_end": past_the_end, "stood": stood, "nothing": nothing})
''')
WORLD_WALK = script('''
call("set_frame", frame=10)
tenth = call("world_diagnostics")
in_export = call("reset_physics")
call("set_frame", frame=5)
rewound = call("world_diagnostics")
refused = call("set_frame", frame=9999)
say({"tenth": tenth, "in_export": in_export, "rewound": rewound, "refused": refused, "cursor": cells()})
''')
WORLD_FILL = script('''
call("state")
call("row_model")
say({"store": call("derived_store")})
''')
WORLD_CAP = script('''
say({"cap": call("derived_store_budget", bytes=1)})
''')
WORLD_SETTLED = script('''
say({"settled": call("derived_store"), "back": call("derived_store_budget", bytes=__DEFAULT__)})
''')
WORLD_REAL_TIME = script('''
call("set_preview", name="real-time")
reset = call("reset_physics")
dropped = call("world_diagnostics")
went = call("set_frame", frame=11)
rebuilt = call("world_diagnostics")
call("set_frame", frame=11)
hit = call("world_diagnostics")
call("step_frame", frames=1)
stepped = call("world_diagnostics")
say({"reset": reset, "dropped": dropped, "went": went, "rebuilt": rebuilt, "hit": hit, "stepped": stepped,
     "cursor": cells()})
''')

EDITS = script('''
report = []


def written(the_name, **params):
    before = cells()
    answer = call(the_name, **params)
    after = cells()
    report.append({"name": the_name, "ok": answer["ok"], "refusal": answer["refusal"],
                   "edit_moved": before["edit"] != after["edit"],
                   "history_same": before["history"] == after["history"],
                   "view_moved": before["view"] != after["view"]})
    return answer


def refused(the_name, **params):
    before = cells()
    answer = call(the_name, **params)
    after = cells()
    report.append({"name": the_name, "refused": not answer["ok"], "ok": answer["ok"],
                   "refusal": answer["refusal"], "edit_same": before["edit"] == after["edit"]})
    return answer


call("new_project")
call("add_model", path=__CHAIN__)
call("select_row", row="model:0")
refused("motion_set_key", bone="no-such-bone", frame=10, translation="0,0,0")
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
refused("motion_delete_camera_key", frame=99)
refused("set_key_curve", bone=bone, frame=99, channel="rotation", curve="10,20,30,40")
refused("motion_restore_record", bone=bone, frame=10)
refused("motion_restore_morph_record", morph=morph, frame=20)
written("motion_set_key", bone=bone, frame=10, translation="1,2,3", rotation="0,0,0,1")
written("set_key_curve", bone=bone, frame=10, channel="rotation", curve="10,20,30,40")
written("set_controller_value", name=bone, frame=12, position="4,5,6")
written("keypose", bone=bone, frame=11)
written("motion_set_camera_key", frame=30, look_at="0,10,0", angle="0,0,0", distance="-30", fov=30)
written("motion_delete_camera_key", frame=30)
before_the_switch = call("state")["data"]
written("switch_physics", on=False)
after_the_switch = call("state")["data"]
written("set_profile", profile="stable")
written("motion_set_morph_key", morph=morph, frame=20, weight=0.5)
call("push_checkpoint")
written("motion_delete_key", bone=bone, frame=10)
written("motion_restore_record", bone=bone, frame=10)
refused("motion_restore_record", bone=bone, frame=40)
call("select_key", row="morph:0", frame=20)
written("delete_key")
written("motion_restore_morph_record", morph=morph, frame=20)
say({"report": report, "bone": bone, "morph": morph, "physics": [before_the_switch["physics"],
     after_the_switch["physics"]], "profiles": [before_the_switch["profile"], after_the_switch["profile"]]})
''')

DIGEST = script('''
call("new_project")
fresh = cells()
timeline = call("timeline")["data"]
edit = call("digest", scope="edit_data")
again = call("digest", scope="edit_data")
content = call("content_digest", scope="edit_data")
batch = call("digest", scope="viewport_batch")
call("open_session", start=10, end=20)
pinned = call("timeline")["data"]
say({"fresh": fresh, "timeline": timeline, "edit": edit, "again": again, "content": content, "batch": batch,
     "pinned": pinned})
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
            cap = host.arm(STORE_CAP.replace("__HELD__", str(held)), "a cap on the account")
            after = host.arm(STORE_AFTER.replace("__DEFAULT__", str(DEFAULT_BUDGET)), "the account again")
        return {"first": first, "cap": cap, "after": after, "held": held}
    return an_arm("store", build)


def the_account_arm():
    def build():
        with Host("t432-the-checkpoint-deltas") as host:
            opened = host.arm(ACCOUNT_OPEN.replace("__CHAIN__", repr(CHAIN)), "the opened session")
            view_only = host.arm(ACCOUNT_VIEW_ONLY, "a call that writes the view alone")
            names = host.arm(ACCOUNT_NAMES, "the two refusals that list their names")
            bone = a_listed_name(names["bone"], "bones: '")
            morph = a_listed_name(names["morph"], "morph(s): '")
            key = host.arm(ACCOUNT_KEY.replace("__BONE__", repr(bone)), "one bone key")
            morph_arm = host.arm(ACCOUNT_MORPH.replace("__MORPH__", repr(morph)), "one morph key")
        return {"opened": opened, "view_only": view_only, "key": key, "morph": morph_arm}
    return an_arm("account", build)


def the_world_arm():
    def build():
        with Host("t432-the-world-walks") as host:
            first = host.arm(WORLD_OPEN.replace("__CHAIN__", repr(CHAIN)), "the session the world walks")
            walk = host.arm(WORLD_WALK, "the world walked, rewound and refused")
            filled = host.arm(WORLD_FILL, "the cells a cap may drop")
            cap = host.arm(WORLD_CAP, "a cap of one byte")
            settled = host.arm(WORLD_SETTLED.replace("__DEFAULT__", str(DEFAULT_BUDGET)), "the settled account")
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


def account_problems(arm):
    problems = []
    opened, view_only = arm["opened"], arm["view_only"]
    step = opened["step"]
    if not step["ok"] or not isinstance(step["data"], dict):
        problems.append("push_checkpoint answered no cells after one added model: %r"
                        % (step.get("refusal") or step.get("data"),))
    elif step["data"].get("deltas") != 1:
        problems.append("the checkpoint of one added model carried %r delta(s) where add_model wrote one"
                        % (step["data"].get("deltas"),))
    elif step["data"].get("checkpoint") is not True:
        problems.append("the checkpoint of one added model answered checkpoint=%r" % (step["data"].get("checkpoint"),))
    quiet = view_only["step"]
    if not quiet["ok"] or not isinstance(quiet["data"], dict):
        problems.append("push_checkpoint after a call that wrote the view alone answered no cells: %r"
                        % (quiet.get("refusal") or quiet.get("data"),))
    else:
        if quiet["data"].get("deltas") != 0:
            problems.append("a call that writes the view alone notes no delta, and the checkpoint carried %r"
                            % (quiet["data"].get("deltas"),))
        if quiet["data"].get("checkpoint") is not False:
            problems.append("a scope whose value did not move answered checkpoint=%r"
                            % (quiet["data"].get("checkpoint"),))
        if view_only["after"]["depth"] != view_only["before"]["depth"]:
            problems.append("a scope whose value did not move pushed a step: depth %r -> %r"
                            % (view_only["before"]["depth"], view_only["after"]["depth"]))
    key = arm["key"]
    if not key["key"]["ok"] or not key["step"]["ok"]:
        problems.append("one bone key on this model was refused (%r), so the checkpoint it stands on is unjudged"
                        % (key["key"].get("refusal"),))
    else:
        if key["step"]["data"].get("deltas") != 1:
            problems.append("the checkpoint of one bone key carried %r delta(s) where that key wrote one"
                            % (key["step"]["data"].get("deltas"),))
        if key["landed"]["edit"] != key["landed"]["history"]:
            problems.append("the value the scope landed is %r and the cell the checkpoint appended is %r: they are"
                            " one value" % (str(key["landed"]["edit"])[:16], str(key["landed"]["history"])[:16]))
        undone = key["undone"]["data"] or {}
        if key["undone"]["ok"] and (undone.get("label") != "motion_set_key" or undone.get("deltas") != 1):
            problems.append("the step an undo took back answered label=%r deltas=%r where it carried the key's one"
                            " delta" % (undone.get("label"), undone.get("deltas")))
        if key["back"]["edit"] == key["landed"]["edit"]:
            problems.append("the undo did not put the value back: the edit data is still the one the key wrote")
    morph = arm["morph"]
    taken = morph["taken"]
    if not morph["key"]["ok"] or not taken["ok"]:
        problems.append("one morph key (or the checkpoint over it) was refused: %r"
                        % (morph["key"].get("refusal") or taken.get("refusal"),))
    else:
        if morph["step"]["data"].get("deltas") != 1:
            problems.append("the checkpoint of one morph key carried %r delta(s)" % (morph["step"]["data"].get("deltas"),))
        if taken["data"].get("deltas") != 2:
            problems.append("one call that takes a key and its emptied track away carried %r delta(s) where that is"
                            " two writes" % (taken["data"].get("deltas"),))
        if morph["key"]["ok"] and morph["rows_before"] < 1:
            problems.append("the morph the key was written on holds no row in this scene: the two writes below are"
                            " not about a row this session carries")
    return problems


def world_problems(arm):
    problems = []
    first, walk, settled, again = arm["first"], arm["walk"], arm["settled"], arm["again"]
    fresh = first["fresh"]["data"] or {}
    if fresh.get("world_builds") != 0 or fresh.get("steps") != 0:
        problems.append("a session nobody moved holds no world, and this one answers world_builds=%r steps=%r"
                        % (fresh.get("world_builds"), fresh.get("steps")))
    if first["past_the_end"]["ok"] or "[0, 0]" not in first["past_the_end"]["refusal"]:
        problems.append("a new project's timeline ends on its start frame, and set_frame(10) answered %r"
                        % (first["past_the_end"].get("refusal") or "yes",))
    tenth = walk["tenth"]["data"] or {}
    if tenth.get("world_builds") != 1:
        problems.append("the first move built the world %r time(s) where it builds once"
                        % (tenth.get("world_builds"),))
    if not isinstance(tenth.get("steps"), int) or tenth["steps"] <= 0 or tenth.get("substeps", 0) <= 0:
        problems.append("the world walked the segment and took substeps, and this reading answers steps=%r"
                        " substeps=%r" % (tenth.get("steps"), tenth.get("substeps")))
    if walk["cursor"]["cursor"] != 5:
        problems.append("the rewind put the cursor on %r where it named frame 5" % (walk["cursor"]["cursor"],))
    rewound = walk["rewound"]["data"] or {}
    if rewound.get("snapshot_restores") != 1:
        problems.append("a frame behind the world was reached from a snapshot %r time(s) where the ring puts it back"
                        " once" % (rewound.get("snapshot_restores"),))
    if rewound.get("replayed_frames") != 5:
        problems.append("the frames between that snapshot and the target were walked again %r time(s) where the"
                        " target is five frames past the start" % (rewound.get("replayed_frames"),))
    if rewound.get("world_builds") != tenth.get("world_builds"):
        problems.append("the snapshot answered the rewind, and the world was built again: %r -> %r"
                        % (tenth.get("world_builds"), rewound.get("world_builds")))
    if walk["refused"]["ok"]:
        problems.append("a frame past the timeline's end was accepted")
    if "is not in [start, end]" not in walk["refused"]["refusal"]:
        problems.append("the refusal of a frame past the end does not name the segment: %r"
                        % (walk["refused"]["refusal"],))
    if walk["in_export"]["ok"] or "'export'" not in walk["in_export"]["refusal"] \
            or "'real-time'" not in walk["in_export"]["refusal"]:
        problems.append("in the export preview reset_physics is refused by name and the refusal names both previews,"
                        " and this one answers %r" % (walk["in_export"].get("refusal") or "yes",))
    if first["nothing"]["ok"] or "nothing to reseed" not in first["nothing"]["refusal"]:
        problems.append("in the real-time preview a store that holds no world has nothing to reseed, and this call"
                        " answered %r" % (first["nothing"].get("refusal") or "yes",))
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
    reset, rebuilt, hit, stepped = again["reset"], again["rebuilt"]["data"] or {}, again["hit"]["data"] or {}, \
        again["stepped"]["data"] or {}
    if not reset["ok"]:
        problems.append("in the real-time preview reset_physics threw the world away, and this one answered %r"
                        % (reset.get("refusal"),))
    dropped_now = again["dropped"]["data"] or {}
    if dropped_now.get("world_builds") != tenth.get("world_builds"):
        problems.append("the store holds no world after the reset, and the build count it dropped reads %r where it"
                        " stood at %r" % (dropped_now.get("world_builds"), tenth.get("world_builds")))
    if dropped_now.get("substeps") != 0:
        problems.append("the account of the world that was dropped went with it, and %r substep(s) stand"
                        % (dropped_now.get("substeps"),))
    if rebuilt.get("world_builds") != tenth.get("world_builds", 0) + 1:
        problems.append("the move after the reset built the world again: world_builds reads %r where %r stood"
                        % (rebuilt.get("world_builds"), tenth.get("world_builds")))
    if not rebuilt.get("substeps"):
        problems.append("the rebuilt world walked the frame it was built on and took %r substep(s)"
                        % (rebuilt.get("substeps"),))
    if stepped.get("world_builds") != rebuilt.get("world_builds"):
        problems.append("one frame on needs no second build: %r -> %r"
                        % (rebuilt.get("world_builds"), stepped.get("world_builds")))
    if hit.get("hit") is not True or hit.get("substeps") != 0:
        problems.append("a frame the world already stands on is a hit and takes no substep; this one answers hit=%r"
                        " substeps=%r" % (hit.get("hit"), hit.get("substeps")))
    if hit.get("world_builds") != rebuilt.get("world_builds"):
        problems.append("a hit built the world again: %r -> %r" % (rebuilt.get("world_builds"), hit.get("world_builds")))
    if again["cursor"]["cursor"] != 12:
        problems.append("step_frame moved the cursor to %r where one frame on from 11 is 12" % (again["cursor"]["cursor"],))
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
    if (arm["content"]["data"] or {}).get("value") != edit.get("value"):
        problems.append("the operator's own face names %r where the reading-shaped one names %r: they are one digest"
                        % (str((arm["content"]["data"] or {}).get("value"))[:16], str(edit.get("value"))[:16]))
    if arm["batch"]["ok"] or not arm["batch"]["refusal"]:
        problems.append("the digest of a batch this layer cannot assemble was answered instead of refused")
    timeline = arm["timeline"] or {}
    if timeline.get("start_frame") != 0 or timeline.get("end_frame") != 0:
        problems.append("the timeline of a new project starts and ends at %r/%r where a new project stands on its"
                        " start frame" % (timeline.get("start_frame"), timeline.get("end_frame")))
    if timeline.get("end_pinned") is not False:
        problems.append("the new project's end is pinned=%r" % (timeline.get("end_pinned"),))
    if timeline.get("camera_keys") != 0:
        problems.append("the new project's camera track holds %r key(s)" % (timeline.get("camera_keys"),))
    if not isinstance(timeline.get("fps"), int) or timeline["fps"] <= 0:
        problems.append("the timeline answers %r frame(s) per second" % (timeline.get("fps"),))
    pinned = arm["pinned"] or {}
    if pinned.get("end_pinned") is not True or pinned.get("pinned_end") != 20:
        problems.append("the session this call opened names its end at frame 20, and the timeline answers"
                        " end_pinned=%r pinned_end=%r" % (pinned.get("end_pinned"), pinned.get("pinned_end")))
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
        if item["name"] == "delete_key":
            if not item["view_moved"]:
                problems.append("delete_key takes the selected key away and left the view's picture key where it stood")
        elif item["view_moved"]:
            problems.append("%r moved the view's picture key where its face says the view is not written" % (item["name"],))
    if arm["physics"][0] is not True or arm["physics"][1] is not False:
        problems.append("switch_physics off left the document's physics cell at %r -> %r" % tuple(arm["physics"]))
    return problems


class TheReadingsTheDoorAnswersTest(unittest.TestCase):

    def test_the_store_account_names_the_store(self):
        arm = the_store_arm()
        problems = store_problems(arm)
        print("[T432] store: held=%r budget=%r frames=%r" % (arm["first"]["first"]["data"]["held_bytes"],
                                                             arm["first"]["first"]["data"]["budget_bytes"],
                                                             arm["first"]["first"]["data"]["frames_held"]))
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = json.loads(json.dumps(arm))
        doctored["first"]["second"]["data"]["held_bytes"] += 1
        self.assertTrue(store_problems(doctored), "two readings that disagree on the bytes were accepted")
        doctored = json.loads(json.dumps(arm))
        doctored["cap"]["cap"]["data"]["budget_bytes"] = 0
        red = store_problems(doctored)
        self.assertTrue(red, "a cap the account does not answer with was accepted")
        self.assertIn("budget", " ".join(red))

    def test_the_checkpoint_carries_the_deltas_it_wrote(self):
        arm = the_account_arm()
        problems = account_problems(arm)
        print("[T432] account: deltas=%r view-only=%r two-writes=%r"
              % (arm["opened"]["step"]["data"].get("deltas"), arm["view_only"]["step"]["data"].get("deltas"),
                 arm["morph"]["taken"]["data"].get("deltas")))
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = json.loads(json.dumps(arm))
        doctored["opened"]["step"]["data"]["deltas"] = 0
        red = account_problems(doctored)
        self.assertTrue(red, "a checkpoint that carried no delta for one added model was accepted")
        self.assertIn("add_model", " ".join(red))
        doctored = json.loads(json.dumps(arm))
        doctored["view_only"]["step"]["data"]["deltas"] = 1
        self.assertTrue(account_problems(doctored),
                        "a view-only call that noted a delta was accepted")
        doctored = json.loads(json.dumps(arm))
        doctored["morph"]["taken"]["data"]["deltas"] = 1
        red = account_problems(doctored)
        self.assertTrue(red, "a call that wrote twice was read as one write")
        self.assertIn("two writes", " ".join(red))

    def test_the_digest_names_the_scope_it_was_asked_for(self):
        arm = the_digest_arm()
        problems = digest_problems(arm)
        print("[T432] digest: %r over scope %r; timeline %r"
              % (str((arm["edit"]["data"] or {}).get("value"))[:16], (arm["edit"]["data"] or {}).get("scope"),
                 arm["timeline"]))
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = json.loads(json.dumps(arm))
        doctored["content"]["data"]["value"] = "0" * 64
        red = digest_problems(doctored)
        self.assertTrue(red, "two spellings of one digest that disagree were accepted")
        self.assertIn("one digest", " ".join(red))
        doctored = json.loads(json.dumps(arm))
        doctored["batch"]["ok"] = True
        self.assertTrue(digest_problems(doctored), "a batch this layer cannot assemble was accepted")
        doctored = json.loads(json.dumps(arm))
        doctored["pinned"]["pinned_end"] = 0
        red = digest_problems(doctored)
        self.assertTrue(red, "a pinned end the call named was read as unpinned")
        self.assertIn("pinned", " ".join(red))

    def test_the_world_is_walked_rewound_and_reset(self):
        arm = the_world_arm()
        problems = world_problems(arm)
        print("[T432] world: tenth=%r rewound=%r rebuilt=%r hit=%r"
              % (arm["walk"]["tenth"]["data"], arm["walk"]["rewound"]["data"], arm["again"]["rebuilt"]["data"],
                 arm["again"]["hit"]["data"]))
        self.assertEqual(problems, [], "\n".join(problems))
        doctored = json.loads(json.dumps(arm))
        doctored["walk"]["rewound"]["data"]["snapshot_restores"] = 0
        red = world_problems(doctored)
        self.assertTrue(red, "a rewind that took no snapshot was accepted")
        self.assertIn("snapshot", " ".join(red))
        doctored = json.loads(json.dumps(arm))
        doctored["settled"]["settled"]["data"]["held"]["world"] = 0
        red = world_problems(doctored)
        self.assertTrue(red, "a cap that took the world away was accepted")
        self.assertIn("world", " ".join(red))
        doctored = json.loads(json.dumps(arm))
        doctored["again"]["hit"]["data"]["substeps"] = 4
        self.assertTrue(world_problems(doctored), "a hit that took substeps was accepted")

    def test_every_edit_write_door_lands_its_value(self):
        arm = the_edit_writes_arm()
        problems = edit_problems(arm)
        names = [item["name"] for item in arm["report"] if "refused" not in item]
        print("[T432] edit writes: %d door(s) ran, %d refusal(s)" % (len(names), len(arm["report"]) - len(names)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(len(names), 13, "the thirteen doors this case names are not the thirteen it ran: %r" % (names,))
        doctored = json.loads(json.dumps(arm))
        door = [item for item in doctored["report"] if item.get("edit_moved") is True][0]
        door["edit_moved"] = False
        red = edit_problems(doctored)
        self.assertTrue(red, "a write door that moved nothing was accepted")
        self.assertIn(door["name"], " ".join(red))
        doctored = json.loads(json.dumps(arm))
        door = [item for item in doctored["report"] if item.get("history_same") is True][0]
        door["history_same"] = False
        self.assertTrue(edit_problems(doctored), "a write door that wrote the history was accepted")
        doctored = json.loads(json.dumps(arm))
        for item in doctored["report"]:
            if "refused" in item:
                item["refused"] = False
                break
        self.assertTrue(edit_problems(doctored), "a call that was not refused was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
