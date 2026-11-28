#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐帧姿态表：范围内的任意一帧都答得出来，答案与"先把镜头停到那一帧再问"逐位相同；范围外仍具名拒绝；
把表压掉再问同一帧，答案一个字节不变；写一次键之后同一帧的答案就变了。

配方是三份样机：裙腿（帧 0 / 12 / 24，第 12 帧四个顶点各 0.75）与后物理形变（帧 7 / 23 / 30，最后那一帧在表尾）。
每一问都走控制端口，于是每一段脚本都是自己那一层最外层作用域——表是否被淘汰、淘汰数动没动，都在这条接缝上看。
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

import tmp_root  # noqa: E402
from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t171-the-pose-table-answers-any-frame")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MARK = "[T171] "
DEFAULT_BUDGET = 268435456
#: 每一份样机要问的帧：第一个与最后一个都在里面，最后那一帧就是表的末端。
SCENES = {
    "skirt": (os.path.join(FIXTURES, "leg-through-skirt.pmx"),
              os.path.join(FIXTURES, "leg-through-skirt.vmd"), (0, 12, 24)),
    "deform": (os.path.join(FIXTURES, "deform-after-physics.pmx"),
               os.path.join(FIXTURES, "deform-after-physics.vmd"), (7, 23, 30)),
}
#: 写键那一帧的骨名取资产自己写下的名字：这一对键是本样机的关键帧之一。
WRITTEN_BONE = "\u5de6\u8db3"

CALLS = """
import json
import mmdm


def call(the_name, **params):
    try:
        answer = mmdm.invoke_operator(the_name, **params)
        data = answer.get("data")
        return {"ok": True, "data": data, "text": json.dumps(data, ensure_ascii=False, sort_keys=True)}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        said = (held or {}).get("error") if isinstance(held, dict) else str(exc)
        return {"ok": False, "data": None, "text": str(said)[:400]}


def say(payload):
    print(__MARK__ + json.dumps(payload, ensure_ascii=False, sort_keys=True))


report = {}
"""


def script(body):
    return CALLS.replace("__MARK__", repr(MARK)) + body


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def a_scene(where):
    model, motion, _frames = SCENES[where]
    return ('call("new_project")\n'
            'call("add_model", path=%r)\n'
            'call("select_row", row="model:0")\n'
            'call("open_motion", path=%r)\n'
            'call("set_start_frame", frame=0)\n'
            'call("set_preview", name="export")\n' % (model, motion))


class Host(object):
    """一台无窗口宿主：一次请求一段脚本，于是每一段脚本都是自己那一层最外层作用域。"""

    def __init__(self, label):
        self.port = PortOnAHostWithNoWindow(label=label)

    def run(self, code, what):
        answer = run_code(self.port.port, script(code + "\nsay(report)\n"))
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer, ensure_ascii=False))))
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(MARK):
                return json.loads(line[len(MARK):])
        raise AssertionError("%s printed no %s line: %s"
                             % (what, MARK, fold(json.dumps(answer, ensure_ascii=False))))

    def close(self):
        self.port.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


def the_run():
    if "run" in _RUN:
        return _RUN["run"]
    with Host("pose-table") as host:
        answers = {}
        for where in sorted(SCENES):
            frames = SCENES[where][2]
            body = a_scene(where)
            body += "for frame in %r:\n    report['frame_%%d' %% frame] = call('try_poses', frame=frame)\n" % (frames,)
            body += "report['store'] = call('derived_store')\n"
            table = host.run(body, "%s from the table" % where)
            body = a_scene(where)
            body += "for frame in %r:\n" % (frames,)
            body += "    call('set_frame', frame=frame)\n"
            body += "    report['frame_%d' % frame] = call('try_poses', frame=frame)\n"
            cursor = host.run(body, "%s after standing on each frame" % where)
            answers[where] = {"table": {key: table[key]["text"] for key in table if key.startswith("frame_")},
                              "cursor": {key: cursor[key]["text"] for key in cursor if key.startswith("frame_")},
                              "frames": frames}
        refusals = host.run(a_scene("skirt") + (
            "report['timeline'] = call('timeline')\n"
            "report['inside'] = call('try_poses', frame=12)\n"
            "report['below'] = call('try_poses', frame=-1)\n"
            "report['above'] = call('try_poses', frame=25)\n"), "the two ends")
        keyed = host.run(a_scene("skirt") + (
            "report['before'] = call('try_poses', frame=12)\n"
            "report['written'] = call('motion_set_key', name=%r, frame=12, translation=[0.0, 0.25, 0.0])\n"
            "report['after'] = call('try_poses', frame=12)\n" % (WRITTEN_BONE,)), "one key written")
        held = host.run(a_scene("skirt") + (
            "report['store'] = call('derived_store')\n"
            "report['answer'] = call('try_poses', frame=12)\n"), "the table held")
        host.run("report['cap'] = call('derived_store_budget', bytes=1)\n", "the cap")
        dropped = host.run(
            "report['store'] = call('derived_store')\n"
            "report['answer'] = call('try_poses', frame=12)\n"
            "report['back'] = call('derived_store_budget', bytes=%d)\n" % (DEFAULT_BUDGET,), "the table dropped")
        store = {"held": held["store"]["data"], "dropped": dropped["store"]["data"],
                 "before": held["answer"]["text"], "after": dropped["answer"]["text"],
                 "cap": dropped["back"]["data"]}
    _RUN["run"] = {"answers": answers, "refusals": refusals, "keyed": keyed, "store": store}
    return _RUN["run"]


def answer_problems(answers):
    problems = []
    for where in sorted(answers):
        held = answers[where]
        if sorted(held["table"]) != sorted(held["cursor"]):
            problems.append("%s: 两趟问的不是同一批帧 %r / %r" % (where, sorted(held["table"]), sorted(held["cursor"])))
            continue
        for key in sorted(held["table"]):
            if held["table"][key] != held["cursor"][key]:
                problems.append("%s %s: 表里答的是 %s，站到那一帧再问是 %s"
                                % (where, key, fold(held["table"][key], 300), fold(held["cursor"][key], 300)))
        last = "frame_%d" % (held["frames"][-1],)
        if last not in held["table"]:
            problems.append("%s: 最后那一帧 %s 没问" % (where, last))
    return problems


def refusal_problems(refusals):
    problems = []
    timeline = (refusals.get("timeline") or {}).get("data") or {}
    first, last = timeline.get("start_frame"), timeline.get("max_key_frame")
    if not isinstance(first, int) or not isinstance(last, int):
        return ["timeline 读不到两个端点: %r" % (timeline,)]
    if not (refusals.get("inside") or {}).get("ok"):
        problems.append("范围内的帧被拒绝了: %s" % fold(refusals.get("inside", {}).get("text"), 300))
    for key, asked in (("below", first - 1), ("above", last + 1)):
        held = refusals.get(key) or {}
        if held.get("ok"):
            problems.append("%s（帧 %d）没有被拒绝，答案是 %r" % (key, asked, held.get("data")))
            continue
        said = held.get("text") or ""
        for word in (str(asked), str(first), str(last)):
            if word not in said:
                problems.append("%s 的拒绝里点不出 %r：%s" % (key, word, fold(said, 300)))
    return problems


def key_problems(keyed):
    problems = []
    if not (keyed.get("written") or {}).get("ok"):
        return ["写键被拒绝了: %s" % fold(keyed.get("written", {}).get("text"), 300)]
    before = (keyed.get("before") or {}).get("text")
    after = (keyed.get("after") or {}).get("text")
    if not before or not after:
        problems.append("写键前后有一次没答出来: %r / %r" % (before, after))
    elif before == after:
        problems.append("写了一次键之后同一帧的答案一个字节都没变: %s" % fold(before, 300))
    return problems


def store_problems(store):
    problems = []
    held = (store.get("held") or {}).get("held") or {}
    after = (store.get("dropped") or {}).get("held") or {}
    dropped = (store.get("dropped") or {}).get("dropped") or {}
    if not isinstance(held.get("pose_table"), int):
        problems.append("这一格账里没有姿态表那一行: %r" % (sorted(held),))
        return problems
    if held["pose_table"] <= 0:
        problems.append("表在手上的时候账里读到 %r 字节" % (held["pose_table"],))
    if after.get("pose_table") != 0:
        problems.append("压掉之后账里还读到 %r 字节" % (after.get("pose_table"),))
    if not isinstance(dropped.get("pose_table"), int) or dropped["pose_table"] < 1:
        problems.append("压掉之后淘汰数没动: %r" % (dropped.get("pose_table"),))
    if store.get("before") != store.get("after"):
        problems.append("压掉表之后同一帧的答案变了: %s"
                        % fold(store.get("before"), 200))
    if (store.get("cap") or {}).get("budget_bytes") != DEFAULT_BUDGET:
        problems.append("这一跑没把预算放回去: %r" % (store.get("cap"),))
    return problems


def all_problems(run):
    return (answer_problems(run["answers"]) + refusal_problems(run["refusals"]) + key_problems(run["keyed"]) +
            store_problems(run["store"]))


def doctored(changes):
    run = json.loads(json.dumps(the_run()))
    changes(run)
    return run


class ThePoseTableAnswersAnyFrameTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.reading = the_run()

    def test_a_frame_of_the_range_answers_what_standing_on_it_answers(self):
        problems = answer_problems(self.reading["answers"])
        self.assertEqual(problems, [], "\n".join(problems))
        for where in sorted(self.reading["answers"]):
            print("%s%s: %d 帧逐位相同，最后一帧是 %d"
                  % (MARK, where, len(self.reading["answers"][where]["table"]),
                     self.reading["answers"][where]["frames"][-1]))

    def test_a_frame_outside_the_range_is_refused_by_name(self):
        problems = refusal_problems(self.reading["refusals"])
        self.assertEqual(problems, [], "\n".join(problems))
        for key in ("below", "above"):
            print("%s%s: %s" % (MARK, key, fold((self.reading["refusals"].get(key) or {}).get("text"), 220)))

    def test_a_written_key_takes_the_table_with_it(self):
        problems = key_problems(self.reading["keyed"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s写键之后: %s" % (MARK, fold((self.reading["keyed"].get("after") or {}).get("text"), 220)))

    def test_the_table_is_one_cell_of_the_store_and_a_cap_drops_it(self):
        problems = store_problems(self.reading["store"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("%s表那一格: 在手上 %r 字节，压掉之后 %r 字节、淘汰 %r 次"
              % (MARK, (self.reading["store"]["held"]["held"]).get("pose_table"),
                 (self.reading["store"]["dropped"]["held"]).get("pose_table"),
                 (self.reading["store"]["dropped"]["dropped"]).get("pose_table")))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """只改这一侧手里的读数：判据要拦的那几件事各红一次。"""

    def setUp(self):
        self.assertEqual(all_problems(the_run()), [], "the control run is not green")

    def test_an_answer_that_a_different_frame_gave_is_red(self):
        def swapped(run):
            held = run["answers"]["skirt"]
            held["table"]["frame_12"] = held["table"]["frame_0"]

        problems = answer_problems(doctored(swapped)["answers"])
        self.assertTrue(problems, "答错帧的答案被当成了那一帧的答案")
        self.assertIn("frame_12", " ".join(problems))
        print("%s counter-proof (another frame's answer): %s" % (MARK, problems[0][:220]))

    def test_a_refusal_that_names_no_end_of_the_range_is_red(self):
        def quiet(run):
            run["refusals"]["above"]["text"] = "try_poses: refusing: that frame is not one this call answers"

        problems = refusal_problems(doctored(quiet)["refusals"])
        self.assertTrue(problems, "点不出两个端点的拒绝被当成了具名拒绝")
        print("%s counter-proof (a nameless refusal): %s" % (MARK, problems[0][:220]))

    def test_a_key_write_that_changed_nothing_is_red(self):
        def same(run):
            run["keyed"]["after"] = run["keyed"]["before"]

        problems = key_problems(doctored(same)["keyed"])
        self.assertTrue(problems, "写了键而答案没变被接受了")
        print("%s counter-proof (a stale table): %s" % (MARK, problems[0][:220]))

    def test_a_cap_that_kept_the_table_is_red(self):
        def kept(run):
            run["store"]["dropped"]["dropped"]["pose_table"] = 0

        problems = store_problems(doctored(kept)["store"])
        self.assertTrue(problems, "压掉之后淘汰数没动被接受了")
        self.assertIn("淘汰", " ".join(problems))
        print("%s counter-proof (a drop nobody counted): %s" % (MARK, problems[0][:220]))


_RUN = {}

if __name__ == "__main__":
    unittest.main(verbosity=2)
