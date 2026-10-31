#!/usr/bin/env python3
"""The switch that decides whether a host opens its control port at all.

This is the half of the old limits-and-preferences module that is not about the wire: which file, which
verb on the command line, and which of the three places says why. The three limits themselves are judged
on the wire now (tests/test_381_the_wire_runs_one_request.py), because the answer no longer carries them.

削过：限额那三条与那一段长活的 status 格读的都是旧答案，随旧形状一起走了；慢读者那一条也删了。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。

import os
import socket
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from control_port_support import (
    PUBLISHED_FILE,
    Port,
    fold,
    setUpModule,              # noqa: F401
)


class ThePreferenceSwitchStopsThePortTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # 不带 flag 时端口用 0（系统挑一个空闲号），没有偏好文件时默认开。
        cls.on_default = Port(argv=[], label="pref-default")
        cls.off = Port(argv=[], preference="off", label="pref-off")
        cls.off.wait_for(1)
        cls.unknown = Port(argv=[], preference="maybe", label="pref-unknown")
        cls.unknown.wait_for(1)
        if cls.unknown.proc.poll() is None:
            cls.unknown.proc.wait()

    @classmethod
    def tearDownClass(cls):
        cls.on_default.close()
        cls.off.close()
        cls.unknown.close()

    def test_a_fresh_install_has_the_port_on(self):
        line = self.on_default.stdout_line
        self.assertEqual(line.get("listening"), "1",
                         "a fresh install (no preference file) did not open the port: %r" % line)
        self.assertEqual(line.get("source"), "default",
                         "with no preference file the source should be default: %r" % line)

    def test_the_switch_is_reported_and_honored_wherever_it_is_set(self):
        line = self.off.stdout_line
        self.assertIsNotNone(line, "with the preference switch off there is no such line on stdout (off has to be visible): %s"
                             % fold("\n".join(self.off.lines)))
        self.assertEqual(line.get("listening"), "0",
                         "the preference switch says off while that line says the port is listening: %r" % line)
        self.assertEqual(line.get("source"), "preference",
                         "the source should be that preference file: %r" % line)
        self.assertIsNone(self.off.port_file,
                          "the port is closed yet %s was written (that would send a human to connect to a port that is "
                          "not there): %s" % (PUBLISHED_FILE, self.off.port_file))
        with Port(argv=["--no-port"], label="no-port") as command_line_off:
            self.assertEqual(command_line_off.stdout_line.get("listening"), "0",
                             "--no-port did not turn the port off: %r" % command_line_off.stdout_line)
            self.assertEqual(command_line_off.stdout_line.get("source"), "command-line",
                             "the source of --no-port should be the command line: %r"
                             % command_line_off.stdout_line)

    def test_an_unreadable_preference_value_is_refused_and_nothing_happens(self):
        self.assertEqual(self.unknown.proc.returncode, 2,
                         "an unrecognised value in the preference file is not a refusal: %s"
                         % fold("\n".join(self.unknown.lines)))
        blob = "\n".join(self.unknown.lines).replace("/", os.sep).replace(chr(92) * 2, chr(92))
        self.assertIn(os.path.normpath(self.unknown.preference_path), blob,
                      "the refusal does not name which file: %s" % fold(blob))
        self.assertIsNone(self.unknown.port_file, "the refused run still wrote the port file")


if __name__ == "__main__":
    unittest.main(verbosity=2)
