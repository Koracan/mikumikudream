#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19：编辑摘要按版本记住 —— 一个版本算一次，同一版本里第二次被点名是 O(1)。

EDIT_SCOPE 那一份摘要今天每被点名一次就整份重算（走一遍场景的字节：骨架、顶点、材质、形态、刚体、关节、
镜头轨、时间轴）。这一条判的是"算几次"：**第一次**点名要算一次，**同一版本**里再点名一次不算（相位账
edit_digest 那一格的 calls 不涨），而交出来的 64 位十六进制值逐位相同。

五条括号，一条会话，一条无窗口宿主（tests/windowless_host_support.py）：

一、这一版本第一次被点名：edit_digest 涨 1，交出一个 sha256。
二、同一版本再点名一次：涨 0，交出的值与第一条逐位相同（不涨的那一格是"记住"而不是"没算出来"）。
三、一条什么都不动的命令（选另一根骨、切到同一帧）：涨 0。
四、一次编辑与它之后那一次点名：涨 1，值变了（版本动了，值就得重算）。
五、编辑推进的那一版本再点名一次：涨 0，值与第四条逐位相同。

反证两臂（都不碰产品）：同一条判据换上一份被改过的读数（把"第二次点名"那一格的 calls 写成 1，把两条
点名交出的值对调）必红，并点名判什么 / 期望什么 / 实际拿到什么。产品级注入那一臂在 tests/test_343。

判不了什么

- 不判算一份摘要用了多久（那是 bench 的事）；这里一格钟都不取。
- 不判"记忆化之后摘要的算法没变"（值逐位相同由 tests/test_121 与既有的那几条字节判据守着）。
- 不判窗口里那条路：这一族只在这条无窗口宿主上判，窗口那一路的消费者是 test_121。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                        # noqa: E402
from door_support import door_script                       # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

PHASES_OP = "phases"
DIGEST_PHASE = "edit_digest"
CALLS_KEY = "calls"
EDIT_SCOPE = "edit_data"
DIGEST_VALUE_CELL = "digest_value"
VALUE_MARK = "T341-VALUE "
HEX64 = re.compile(r"^[0-9a-f]{64}$")

WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
EDIT_COMPONENT = "py"
EDIT_VALUE = 12.3456789

DIGEST_CALL = ("mmdm.invoke_operator('digest', scope=%r, frame='None', start_frame='None', preview='None')['data']"
               % EDIT_SCOPE)
EDIT_CALL = "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, EDIT_VALUE)
QUIET_CALL = ("mmdm.invoke_operator('select_bone', index=%d)['data']\n"
              "mmdm.invoke_operator('set_frame', frame=%d)['data']" % (READ_BRACKET_BONE, WARM_FRAME))
#: 一个版本算一次：第一次点名算一次，同一版本再点名不算，编辑推进版本之后的下一次再算一次。
ONCE = (("the first naming of this version", "", 1),
        ("the same version named again", "", 0),
        ("a command that moved nothing", QUIET_CALL, 0),
        ("an edit and the first naming of the version it made", EDIT_CALL, 1),
        ("the version the edit made, named again", "", 0))
#: 这两对括号点名的是同一个版本：它们交出的值必须逐位相同。
TWINS = ((0, 1), (3, 4))
#: 这一次编辑动了编辑数据：它的前后值必须不同。
MOVED = (1, 3)
#: 这一族里能被另一条判据带进来的注入：两臂都从干净的环境起步（这一票自己的那个在 tests/test_343 里显式传进去）。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED",
              "MMDM_EDIT_DIGEST_FORGOTTEN")


def fold(text, limit=1000):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def naming_code(prefix):
    """这一条括号跑的那段脚本：先跑 prefix，再点名一次编辑数据摘要，并把它交出的值打出来。"""
    script = "import mmdm\nimport json\n"
    if prefix:
        script += prefix + "\n"
    return script + "print(%r + json.dumps(%s['%s']))" % (VALUE_MARK, DIGEST_CALL, DIGEST_VALUE_CELL)


def calls_of(block):
    reading = (block or {}).get(DIGEST_PHASE)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def count_problems(label, wanted, calls):
    if calls is None:
        return ["%s: this bracket carries no %s call count (the reading is %r): without it this criterion"
                " cannot say whether the digest was computed or remembered" % (label, DIGEST_PHASE, calls)]
    if calls != wanted:
        return ["%s: the edit-data digest was computed %d time(s) inside this bracket; one version is digested"
                " once, so the first naming of a version computes it and any later naming of that same version"
                " hands the value over without computing (expected %d, got %d)"
                % (label, calls, wanted, calls)]
    return []


def value_problems(label, wanted, value):
    if not isinstance(value, str) or not HEX64.match(value):
        return ["%s: this bracket handed over %r where the digest of the edit data is a sha256 (64 lowercase"
                " hex digits)" % (label, value)]
    if value != wanted:
        return ["%s: this bracket handed over %r while the same version handed over %r - remembering a value must"
                " not change it (expected %s, got %s)" % (label, value, wanted, wanted, value)]
    return []


def moved_problems(label, before, after):
    if not isinstance(before, str) or not isinstance(after, str):
        return ["%s: one of the two namings handed over no digest at all (%r -> %r)" % (label, before, after)]
    if before == after:
        return ["%s: the edit changed the edit data and the digest of it did not move (%s): a version that moved"
                " has to hand over a new value" % (label, before)]
    return []


def once_per_version_problems(records):
    """一、二、三、四、五：每一格的 calls 与它该有的数一致，两对同版本的括号逐位相同，编辑前后不同。"""
    problems = []
    for record in records:
        problems += count_problems(record["label"], record["wanted"], record["calls"])
    values = [record.get("value") for record in records]
    for left, right in TWINS:
        problems += value_problems(records[right]["label"], values[left], values[right])
    problems += moved_problems("the edit and the naming before it", values[MOVED[0]], values[MOVED[1]])
    return problems


def an_arm(label, env=None):
    """一条会话，五条括号：每一格读数都是这条会话自己报的。env 只给反证那一臂用（tests/test_343）。"""
    for name in INJECTIONS:
        os.environ.pop(name, None)
    port = PortOnAHostWithNoWindow(label, env=env)
    if port.port is None:
        port.close()
        raise AssertionError("the host opened no control port at all: %s" % fold(" | ".join(port.lines)))
    try:
        opened = run(port, "import mmdm\n" + door_script(ground_truth.require_miku(), ground_truth.require_lamb()))
        if not opened.get("ok"):
            raise AssertionError("the door did not open: %s" % fold(json.dumps(opened)))
        for what, code in (("the warm-up selection", "mmdm.invoke_operator('select_bone', index=%d)['data']"
                            % WARMED_BONE),
                           ("the warm-up scrub", "mmdm.invoke_operator('set_frame', frame=%d)['data']" % WARM_FRAME)):
            answer = run(port, "import mmdm\n" + code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
        records = []
        for label, prefix, wanted in ONCE:
            records.append(bracket(port, label, prefix, wanted))
        return records
    finally:
        port.close()


def run(port, code):
    return port.ask_json({"op": "run_script", "script": code})


def phases(port):
    block = port.ask_json({"op": PHASES_OP}).get(PHASES_OP)
    return block if isinstance(block, dict) else {}


def printed(answer, mark):
    for line in (answer.get("text") or "").splitlines():
        if line.startswith(mark):
            return json.loads(line[len(mark):])
    raise AssertionError("the script printed no %s line: %s" % (mark, fold(json.dumps(answer))))


def bracket(port, label, prefix, wanted):
    before = phases(port)
    answer = run(port, naming_code(prefix))
    after = phases(port)
    if not answer.get("ok"):
        raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
    delta = calls_of(after) - calls_of(before) if calls_of(after) is not None and calls_of(before) is not None \
        else None
    record = {"label": label, "wanted": wanted, "calls": delta, "value": printed(answer, VALUE_MARK)}
    print("[T341] %s: edit_digest +%r (expected %d) value=%s"
          % (label, delta, wanted, str(record["value"])[:16]))
    return record


_ARM = {}


def the_arm():
    if "records" not in _ARM:
        _ARM["records"] = an_arm("t341-once-per-version")
    return _ARM["records"]


class OneVersionIsDigestedOnceTest(unittest.TestCase):
    """一到五：这一版本算了一次，再点名不再算，值逐位相同；编辑之后又算一次。"""

    def test_a_version_is_computed_by_its_first_naming_and_remembered_after_it(self):
        records = the_arm()
        problems = once_per_version_problems(records)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T341] A: calls %r; values %r"
              % ([record["calls"] for record in records],
                 [str(record["value"])[:16] for record in records]))

    def test_a_doctored_reading_of_those_five_brackets_is_red(self):
        records = the_arm()
        self.assertEqual(once_per_version_problems(records), [],
                         "the control arm is not green: the counter-proof would spin on nothing")

        paid_twice = [dict(record) for record in records]
        paid_twice[1]["calls"] = 1
        red = once_per_version_problems(paid_twice)
        self.assertTrue(red, "a second naming of one version that computed the digest again is still judged as"
                            " remembering it")
        self.assertIn(records[1]["label"], " | ".join(red),
                      "when it goes red it has to name the bracket it judged: %s" % red)
        self.assertIn("expected 0", " | ".join(red),
                      "when it goes red it has to say how many it expected: %s" % red)
        print("[T341] B: %s" % red[0][:260])

        swapped = [dict(record) for record in records]
        swapped[1]["value"] = "0" * 64
        red = once_per_version_problems(swapped)
        self.assertTrue(red, "two namings of one version that hand over two different values are still judged as"
                            " the same value")
        self.assertIn(records[1]["label"], " | ".join(red))
        print("[T341] C: %s" % red[0][:260])

        spoiled = [dict(record) for record in records]
        spoiled[3]["value"] = records[1]["value"]
        red = once_per_version_problems(spoiled)
        self.assertTrue(red, "an edit whose digest did not move is still judged as a new version")
        print("[T341] D: %s" % red[0][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
