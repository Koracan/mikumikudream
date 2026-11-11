#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""这一批的对账：协议号在三处是同一个号，对外机读出口的号跟着这一批跳一格，
bench 侧按名字取用的那几个相位名是产品自己那本账上的名字。

射程：这一族只判产品自己报出来或自己声明的东西 ——
  * 机读出口（mmdm --api-json）里的两格：control_port.protocol、schema；
  * 读那两格号码的两处 Python 常量（测试侧 control_port_support.PROTOCOL、
    打包侧 portable_common.PORT_PROTOCOL）；
  * 产品自己那本相位账（模块入口 phases 的答案，和 bench 那份名单对照）。
它不读 src/ 下的任何文本，不取时间，不读墙钟，也不看这台机器当时有多忙。

三条，各带一条会失败的路径（反证臂住在判读函数里，红里点名判的是哪一格、期望什么、实际拿到什么）：
一，协议号：产品自己声明的那个号是这一批交付的号（mmdm.control/8），读它的两处是同一个串。
二，对外的 Python API 号跟着这一批动了：机读出口的 schema 是 mmdm.api/23 —— 控制端口那一块只声明
   真的还在的东西（两条请求、五格答案），旧的那几张表整块退场；票 04 把"第二个模块块"也从这份出口里
   拿掉，票 14 把算子行上"这条答案带不带数据"那一格拿掉，号各跟着再动一版。
三，bench 侧按名字取的那几个相位名是产品那本账上的名字；退掉的那一格不许再出现在任何一份名单里。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools"), os.path.join(ROOT, "benchmarks")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import PROTOCOL, run_cli   # noqa: E402
import one_beat_occupancy                             # noqa: E402
import portable_common                                # noqa: E402
import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t180-the-batch")

#: The control port protocol number this delivery carries (the product declares it).
DELIVERED_PROTOCOL = "mmdm.control/8"
#: The schema number of the outward machine-readable document: the state answer dropped the cell that counted
#: how many times the derived store recomputed it.
DELIVERED_API_SCHEMA = "mmdm.api/26"
#: The retired phase cell: the hand-over and the upload-and-draw used to share one name.
RETIRED_PHASE = "viewport_beat_present"

#: 读那本相位账的那一段：模块入口就是算子层的出口，所以这是产品自己的读数，不是判据抄的一份。
READ_THE_LEDGER = ("import json, mmdm\n"
                   "print('LEDGER ' + json.dumps(sorted(mmdm.invoke_operator('phases')['data'])))\n")
LEDGER_PREFIX = "LEDGER "


def the_machine_readable_exit():
    """The product's own machine-readable exit (whatever it reports is what this reads)."""
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json answered rc=%s: %s" % (proc.returncode, proc.stderr))
    return json.loads(proc.stdout)


def declared_phase_names():
    """The phase names the product's own ledger answers with (through the one module entry)."""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "read_the_ledger.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(READ_THE_LEDGER)
    proc = run_cli("python", path)
    for line in (proc.stdout or "").splitlines():
        if line.startswith(LEDGER_PREFIX):
            return json.loads(line[len(LEDGER_PREFIX):])
    raise AssertionError("the module entry printed no %r line (rc=%s): %s"
                         % (LEDGER_PREFIX, proc.returncode,
                            " / ".join(line.strip() for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines()
                                       if line.strip())[:600]))


def protocol_problems(reported, expected, where):
    """A number that says which version of the wire this is. Empty = it reads that number."""
    if reported == expected:
        return []
    return ["%s reads %r, expected %r: that number says which version of the wire this is, and the old one is"
            " not allowed to be rewritten in place" % (where, reported, expected)]


def schema_problems(reported, expected):
    """The schema number of the outward document."""
    if reported == expected:
        return []
    return ["the machine-readable exit reports the schema %r, expected %r: this delivery moved that"
            " document's shape, so its number moved with it" % (reported, expected)]


def bench_phase_names():
    """The phase names the bench side takes by name (that bench item's own list, live)."""
    return tuple(sorted(set(one_beat_occupancy.BEAT_PHASES) | {one_beat_occupancy.RESIDENT_PHASE}))


def phase_name_problems(label, names, declared):
    """One list of names against the ledger the product answers (both directions)."""
    problems = []
    extra = sorted(set(names) - set(declared))
    if extra:
        problems.append("%s names phases the ledger does not have: %s (the ledger has %s): the readings"
                        " are taken by name, so a name that is not there is a reading that is not there"
                        % (label, extra, sorted(declared)))
    retired = sorted(set(names) & {RETIRED_PHASE})
    if retired:
        problems.append("%s still names %s: that cell held two things (the hand-over and the upload-and-draw) and"
                        " was split into two, so the old name must not come back" % (label, retired))
    if not declared:
        problems.append("%s: the product's own ledger answers no phase at all, so nothing can be reconciled"
                        % label)
    return problems


class TheBatchIsReconciledTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = the_machine_readable_exit()
        cls.declared = declared_phase_names()

    def test_the_control_port_carries_the_protocol_this_batch_delivers(self):
        reported = (self.payload.get("control_port") or {}).get("protocol")
        problems = protocol_problems(reported, DELIVERED_PROTOCOL,
                                     "the control port's own declaration (control_port.protocol)")
        problems += protocol_problems(PROTOCOL, DELIVERED_PROTOCOL,
                                      "the test side's reader (control_port_support.PROTOCOL)")
        problems += protocol_problems(portable_common.PORT_PROTOCOL, DELIVERED_PROTOCOL,
                                      "the packager's reader (portable_common.PORT_PROTOCOL)")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the protocol number: %s (the product, the test side, the packager)" % reported)

    def test_the_outward_python_api_schema_moved_with_the_control_port_block(self):
        reported = self.payload.get("schema")
        problems = schema_problems(reported, DELIVERED_API_SCHEMA)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the outward machine-readable schema: %s" % reported)

    def test_the_bench_side_names_are_names_the_ledger_answers(self):
        names = bench_phase_names()
        problems = phase_name_problems("the bench item", names, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the bench side reads these phases by name: %s" % json.dumps(sorted(names)))
        print("[T180] the product's own ledger answers: %s" % json.dumps(sorted(self.declared)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
