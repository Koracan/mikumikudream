#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 20：产物证据按版本记住 —— 一个版本编码一次，同一版本里第二次被点名是 O(1)。

一份模型的产物证据（那一份动作编码出来的 VMD 字节数、它的 sha256、里面骨/形态/镜头各几个键）今天每被
点名一次就整份重编码一次（相位账 motion_encode 那一格的 calls）。这一条判的是"编码几次"：**第一次**点名
编码一次，**同一版本**里再点名一次不编码（motion_encode 的 calls 不涨），而交出来的字节数与 sha256 逐位相同。

六条括号，一条会话，一条无窗口宿主（tests/windowless_host_support.py）：

一、这一版本第一次被点名：motion_encode 涨 1，交出一个字节数与一个 sha256。
二、同一版本再点名一次：涨 0，交出的字节数与 sha256 与第一条逐位相同（不涨的那一格是"记住"，不是"没算"）。
三、一条纯读命令（选另一根骨、切到同一帧、读一次状态）：涨 0 —— 纯读算子不触发编码，这一格的口径不变。
四、一次真写（按当前姿态写一个骨键）与它之后那一次点名：涨 1，字节数与 sha256 都变了（版本动了，值就得
   重编码；那条写自己不发编码）。
五、这一版本再点名一次：涨 0，值与第四条逐位相同。
六、装上一条镜头轨（场景的编辑数据动了，产物是**一份模型的动作**）：motion_encode 涨几次不判（那是键的
   保守边界，见 Report），判的是交出来的字节数与 sha256 逐位还是第五条那一份。

反证两臂（都不碰产品）：同一条判据换上一份被改过的读数（把"第二次点名"那一格的 calls 写成 1、把两条点名
交出的 sha256 对调、把"真写之后那一次点名"的值写成没动）必红，并点名判什么 / 期望什么 / 实际拿到什么。
产品级注入那一臂在 tests/test_350。

判不了什么

- 不判编码一份产物用了多久（那是 bench 的事）；这里一格钟都不取。
- 不判"记住之后编码的算法没变"：两臂的值逐位相同由 tests/test_350 判，既有的字节判据继续守着值本身。
- 不判"镜头轨进不进键"：产物是一份模型的动作，镜头轨不进它的字节，所以装镜头轨之后**要不要**再编码一次
  是这一条判不了的（判了就是把一种保守写法钉成规格）。第六条的括号只判值没有跟着动。
- 不判窗口里那条路：这一族只在这条无窗口宿主上判。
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

CAMERA = os.path.join(ROOT, "assets", "fixtures", "camera-only.vmd")

PHASES_OP = "phases"
ENCODE_PHASE = "motion_encode"
CALLS_KEY = "calls"
EVIDENCE_COMMAND = "evidence"
BYTES_CELL = "product_bytes"
SHA_CELL = "product_sha256"
VALUE_MARK = "T349-VALUE "
HEX64 = re.compile(r"^[0-9a-f]{64}$")

WARM_FRAME = 5
WARMED_BONE = 0
READ_BRACKET_BONE = 1
KEY_BONE = "\u30bb\u30f3\u30bf\u30fc"
KEY_FRAME = 300

EVIDENCE_CALL = "mmdm.invoke_operator('%s')['data']" % EVIDENCE_COMMAND
EDIT_CALL = "mmdm.invoke_operator('keypose', bone=%r, frame=%d)['data']" % (KEY_BONE, KEY_FRAME)
QUIET_CALL = ("mmdm.invoke_operator('select_bone', index=%d)['data']\n"
              "mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
              "mmdm.invoke_operator('state')['data']" % (READ_BRACKET_BONE, WARM_FRAME))
CAMERA_CALL = "mmdm.invoke_operator('open_camera', path=%r)['data']" % CAMERA
#: 一个版本编码一次：第一次点名编码一次，同一版本再点名不编码，真写推进版本之后的下一次再编码一次。
ONCE = (("the first naming of this version", "", 1),
        ("the same version named again", "", 0),
        ("a command that read and moved nothing", QUIET_CALL, 0),
        ("a key write and the first naming of the version it made", EDIT_CALL, 1),
        ("the version the key write made, named again", "", 0),
        ("a camera track and the naming after it", CAMERA_CALL, None))
#: 这几对括号点名的是同一个版本：它们交出的字节数与 sha256 必须逐位相同。
TWINS = ((0, 1), (3, 4), (4, 5))
#: 这一次真写动了产物的字节：它前后那两次点名交出的值必须不同。
MOVED = (1, 3)
#: 这一族里能被另一条判据带进来的注入：两臂都从干净的环境起步（这一票自己那个在 tests/test_350 里显式传进去）。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED",
              "MMDM_EDIT_DIGEST_FORGOTTEN", "MMDM_PRODUCT_EVIDENCE_FORGOTTEN")


def fold(text, limit=1000):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def naming_code(prefix):
    """这一条括号跑的那段脚本：先跑 prefix，再点名一次产物证据，并把它交出的那两格打出来。"""
    script = "import mmdm\nimport json\n"
    if prefix:
        script += prefix + "\n"
    return script + ("found = %s\nprint(%r + json.dumps({%r: found[%r], %r: found[%r]}))"
                     % (EVIDENCE_CALL, VALUE_MARK, BYTES_CELL, BYTES_CELL, SHA_CELL, SHA_CELL))


def calls_of(block):
    reading = (block or {}).get(ENCODE_PHASE)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def count_problems(label, wanted, calls):
    if wanted is None:
        return []
    if calls is None:
        return ["%s: this bracket carries no %s call count (the reading is %r): without it this criterion cannot"
                " say whether the product was encoded or remembered" % (label, ENCODE_PHASE, calls)]
    if calls != wanted:
        return ["%s: the product of this model was encoded %d time(s) inside this bracket; one version is encoded"
                " once, so the first naming of a version encodes it and any later naming of that same version hands"
                " the bytes over without encoding them (expected %d, got %d)"
                % (label, calls, wanted, calls)]
    return []


def value_problems(label, wanted, value):
    problems = []
    if not isinstance(value, dict):
        return ["%s: this bracket handed over %r where the product's evidence is two cells" % (label, value)]
    sha = value.get(SHA_CELL)
    if not isinstance(sha, str) or not HEX64.match(sha):
        problems.append("%s: this bracket handed over %r where the sha256 of the product is 64 lowercase hex"
                        " digits" % (label, sha))
    if not isinstance(value.get(BYTES_CELL), int) or int(value.get(BYTES_CELL) or 0) <= 0:
        problems.append("%s: this bracket handed over %r bytes of product" % (label, value.get(BYTES_CELL)))
    if value != wanted:
        problems.append("%s: this bracket handed over %r while the same version handed over %r - remembering the"
                        " product must not change it (expected %s, got %s)"
                        % (label, value, wanted, json.dumps(wanted), json.dumps(value)))
    return problems


def moved_problems(label, before, after):
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ["%s: one of the two namings handed over no product at all (%r -> %r)" % (label, before, after)]
    if before == after:
        return ["%s: the write changed the motion and the product of it did not move (%s bytes): a version that"
                " moved has to hand over a new value" % (label, json.dumps(before))]
    return []


def once_per_version_problems(records):
    """一到六：每一格的 calls 与它该有的数一致，三对同版本的括号逐位相同，真写前后不同。"""
    problems = []
    for record in records:
        problems += count_problems(record["label"], record["wanted"], record["calls"])
    values = [record.get("value") for record in records]
    for left, right in TWINS:
        problems += value_problems(records[right]["label"], values[left], values[right])
    problems += moved_problems("the key write and the naming before it", values[MOVED[0]], values[MOVED[1]])
    return problems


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
    before = calls_of(phases(port))
    answer = run(port, naming_code(prefix))
    after = calls_of(phases(port))
    if not answer.get("ok"):
        raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
    delta = None if before is None or after is None else after - before
    record = {"label": label, "wanted": wanted, "calls": delta, "value": printed(answer, VALUE_MARK)}
    print("[T349] %s: motion_encode +%r (expected %r) bytes=%r sha256=%s"
          % (label, delta, wanted, (record["value"] or {}).get(BYTES_CELL),
             str((record["value"] or {}).get(SHA_CELL))[:16]))
    return record


def an_arm(label, env=None):
    """一条会话，六条括号：每一格读数都是这条会话自己报的。env 只给反证那一臂用（tests/test_350）。"""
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


_ARM = {}


def the_arm():
    if "records" not in _ARM:
        _ARM["records"] = an_arm("t349-once-per-version")
    return _ARM["records"]


class OneVersionIsEncodedOnceTest(unittest.TestCase):
    """一到六：这一版本编码了一次，再点名不再编码，值逐位相同；真写之后又编码一次。"""

    def test_a_version_is_encoded_by_its_first_naming_and_remembered_after_it(self):
        records = the_arm()
        problems = once_per_version_problems(records)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T349] A: calls %r; bytes %r"
              % ([record["calls"] for record in records],
                 [(record["value"] or {}).get(BYTES_CELL) for record in records]))

    def test_a_doctored_reading_of_those_brackets_is_red(self):
        records = the_arm()
        self.assertEqual(once_per_version_problems(records), [],
                         "the control arm is not green: the counter-proof would spin on nothing")

        paid_twice = [dict(record) for record in records]
        paid_twice[1]["calls"] = 1
        red = once_per_version_problems(paid_twice)
        self.assertTrue(red, "a second naming of one version that encoded the product again is still judged as"
                            " remembering it")
        self.assertIn(records[1]["label"], " | ".join(red),
                      "when it goes red it has to name the bracket it judged: %s" % red)
        self.assertIn("expected 0", " | ".join(red),
                      "when it goes red it has to say how many it expected: %s" % red)
        self.assertIn("got 1", " | ".join(red),
                      "when it goes red it has to say what it got: %s" % red)
        print("[T349] B: %s" % red[0][:260])

        swapped = [dict(record) for record in records]
        swapped[1]["value"] = dict(records[1]["value"])
        swapped[1]["value"][SHA_CELL] = "0" * 64
        red = once_per_version_problems(swapped)
        self.assertTrue(red, "two namings of one version that hand over two different products are still judged"
                            " as the same value")
        self.assertIn(records[1]["label"], " | ".join(red))
        print("[T349] C: %s" % red[0][:260])

        spoiled = [dict(record) for record in records]
        spoiled[3]["value"] = records[1]["value"]
        red = once_per_version_problems(spoiled)
        self.assertTrue(red, "a key write whose product did not move is still judged as a new version")
        self.assertIn("the key write and the naming before it", " | ".join(red),
                      "when it goes red it has to name the write it judged: %s" % red)
        print("[T349] D: %s" % red[-1][:260])


if __name__ == "__main__":
    unittest.main(verbosity=2)
