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
二，对外的 Python API 号没有跟着这一批动：机读出口的 schema 仍是 mmdm.api/10 ——
   这一批的读数（上传账那几格）不进那份文档的形状，动的是控制端口自己那一块。
   把期望换成 /9，同一段判读必须红。
三，bench 侧按名字取的那几个相位名是产品自己声明的那张表里的名字；退掉的那一格
   （从前两件事共用一个名字）不许再出现在任何一份名单里。
   把一个名字换成它，同一段判读必须红。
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
#: The schema number of the outward machine-readable document: this delivery did not move its shape.
DELIVERED_API_SCHEMA = "mmdm.api/10"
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

    def test_a_protocol_number_that_is_not_this_batch_delivery_is_red_and_names_it(self):
        control = protocol_problems(DELIVERED_PROTOCOL, DELIVERED_PROTOCOL, "the control arm")
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = protocol_problems("mmdm.control/6", DELIVERED_PROTOCOL,
                                     "the control port's own declaration (control_port.protocol)")
        self.assertTrue(problems, "a protocol number that is not the one this delivery carries is judged as fine")
        text = "\n".join(problems)
        self.assertIn(DELIVERED_PROTOCOL, text, "when it goes red it has to name the number it expected: %s" % text)
        self.assertIn("mmdm.control/6", text, "when it goes red it has to name the number it read: %s" % text)
        print("[T180] counter-proof arm: red as it must be -- %s" % text)

    def test_the_outward_python_api_schema_did_not_move_with_this_batch(self):
        reported = self.payload.get("schema")
        problems = schema_problems(reported, DELIVERED_API_SCHEMA)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the outward machine-readable schema: %s" % reported)

    def test_an_api_schema_that_moved_is_red_and_names_it(self):
        control = schema_problems(DELIVERED_API_SCHEMA, DELIVERED_API_SCHEMA)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = schema_problems("mmdm.api/9", DELIVERED_API_SCHEMA)
        self.assertTrue(problems, "a schema number that moved is judged as fine")
        text = "\n".join(problems)
        self.assertIn(DELIVERED_API_SCHEMA, text, "when it goes red it has to name the number it expected: %s" % text)
        self.assertIn("mmdm.api/9", text, "when it goes red it has to name the number it read: %s" % text)
        print("[T180] counter-proof arm: red as it must be -- %s" % text)

    def test_the_bench_side_names_are_names_the_declaration_declares(self):
        names = bench_phase_names()
        problems = phase_name_problems("the bench item", names, self.declared)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T180] the bench side reads these phases by name: %s" % json.dumps(sorted(names)))

    def test_a_bench_side_name_the_declaration_does_not_have_is_red_and_names_it(self):
        control = phase_name_problems("the bench item", bench_phase_names(), self.declared)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        broken = list(bench_phase_names()) + [RETIRED_PHASE]
        problems = phase_name_problems("the bench item", broken, self.declared)
        self.assertTrue(problems, "a name the declaration does not have is judged as fine")
        text = "\n".join(problems)
        self.assertIn(RETIRED_PHASE, text, "when it goes red it has to name the name it judged: %s" % text)
        print("[T180] counter-proof arm: red as it must be -- %s" % text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
