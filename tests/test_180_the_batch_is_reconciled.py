#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""这一批的对账：协议号在三处是同一个号，对外的机读出口没有跟着涨，
bench 侧按名字取相位用的名字是产品自己声明的那张表里的名字。

射程：这一族只判产品自己报出来或自己声明的东西 ——
  * 机读出口（mmdm --api-json）里的三格：control_port.protocol、schema、control_port.phase_fields；
  * 读那两格号码的两处 Python 常量（测试侧 control_port_support.PROTOCOL、
    打包侧 portable_common.PORT_PROTOCOL）；
  * bench 侧按名字取的那几个相位名（benchmarks/one_beat_occupancy.py 自己那一份）。
它不读 src/ 下的任何文本，不取时间，不读墙钟，也不看这台机器当时有多忙。

三条，各带一条会失败的路径（反证臂住在判读函数里，红里点名判的是哪一格、期望什么、实际拿到什么）：
一，协议号：产品自己声明的那个号是这一批交付的号（mmdm.control/7），读它的两处是同一个串。
   把期望换成旧号（/6），同一段判读必须红。
二，对外的 Python API 号跟着这一批动了：机读出口的 schema 是 mmdm.api/17 ——
   池里可以有几份模型：多出 delete_model / move_model / import_model / set_key_curve 四个算子，
   读数多出点名一份模型的那几格（model_identity / model_index / model_order），工程文件写到版本 3。
   把期望换成 /16，同一段判读必须红。
三，bench 侧按名字取的那几个相位名是产品自己声明的那张表里的名字；退掉的那一格
   （从前两件事共用一个名字）不许再出现在任何一份名单里。
   把一个名字换成它，同一段判读必须红。
票 10 削过：删了3 条只做反证（旧协议号 / 旧 schema / 退役相位名）；留下的三条判的是三处同一个协议号、机读出口的 schema、以及 bench 侧按名字取的那几个相位。正控的反证今天由注入的坏法给（票面那张表），要重新立一条只做反证的用例，先答它拦住的是哪件真事。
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
import portable_common                                # noqa: E402
import one_beat_occupancy                             # noqa: E402

#: The control port protocol number this delivery carries (the product declares it).
DELIVERED_PROTOCOL = "mmdm.control/7"
#: The schema number of the outward machine-readable document: the bone overlay left the cpu renderer.
DELIVERED_API_SCHEMA = "mmdm.api/17"
#: The retired phase cell: the hand-over and the upload-and-draw used to share one name.
RETIRED_PHASE = "viewport_beat_present"


def the_machine_readable_exit():
    """The product's own machine-readable exit (whatever it reports is what this reads)."""
    proc = run_cli("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json answered rc=%s: %s" % (proc.returncode, proc.stderr))
    return json.loads(proc.stdout)


def declared_phase_names(payload):
    """The phase name table the product declares (the same exit, that block)."""
    table = ((payload.get("control_port") or {}).get("phase_fields")) or []
    return [str(row.get("name") or "") for row in table if isinstance(row, dict)]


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
    return ["the machine-readable exit reports the schema %r, expected %r: this delivery did not move that"
            " document's shape, so its number did not move either" % (reported, expected)]


def bench_phase_names():
    """The phase names the bench side takes by name (that bench item's own list, live)."""
    return tuple(sorted(set(one_beat_occupancy.BEAT_PHASES) | {one_beat_occupancy.RESIDENT_PHASE}))


def phase_name_problems(label, names, declared):
    """One list of names against the table the product declares (both directions)."""
    problems = []
    extra = sorted(set(names) - set(declared))
    if extra:
        problems.append("%s names phases the declaration does not have: %s (the declaration has %s): the readings"
                        " are taken by name, so a name that is not there is a reading that is not there"
                        % (label, extra, sorted(declared)))
    retired = sorted(set(names) & {RETIRED_PHASE})
    if retired:
        problems.append("%s still names %s: that cell held two things (the hand-over and the upload-and-draw) and"
                        " was split into two, so the old name must not come back" % (label, retired))
    return problems


class TheBatchIsReconciledTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.payload = the_machine_readable_exit()
        cls.declared = declared_phase_names(cls.payload)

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

    def test_the_outward_python_api_schema_moved_with_the_reading_cell(self):
        reported = self.payload.get("schema")
        problems = schema_problems(reported, DELIVERED_API_SCHEMA)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the outward machine-readable schema: %s" % reported)

    def test_the_bench_side_names_are_names_the_declaration_declares(self):
        names = bench_phase_names()
        problems = phase_name_problems("the bench item", names, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the bench side reads these phases by name: %s" % json.dumps(sorted(names)))

if __name__ == "__main__":
    unittest.main(verbosity=2)
