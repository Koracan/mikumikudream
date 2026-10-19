#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import gui_cache_guard          # noqa: E402
import hashing                   # noqa: E402
import portable_common as common   # noqa: E402

MISE = "mise"
BUILD_COMMAND = [MISE, "run", "build"]
DEV_BUILD_DIR = os.path.join(ROOT, "build")
PROBE_DIR = os.path.join(DEV_BUILD_DIR, "link-probe")
CACHE_NAME = "CMakeCache.txt"

JUDGED_EXES = (common.CLI_BUILD_NAME, common.GUI_BUILD_NAME)

BUILD_TIMEOUT = 3600
LINK_LINE = re.compile(r"^\[\d+/\d+\] Linking CXX executable (\S+)", re.MULTILINE)
COMPILE_LINE = re.compile(r"^\[\d+/\d+\] Building CXX object (\S+)", re.MULTILINE)


def log_lines(text):
    return [line for line in (text or "").splitlines() if line.strip()]


def linked_exes(log):
    return {name.rstrip(";").strip().lower() for name in LINK_LINE.findall(log)}


def compiled_objects(log):
    return COMPILE_LINE.findall(log)


def tail(text, limit=40):
    lines = log_lines(text)
    return "\n".join(lines[-limit:])


def cache_value(build_dir, key):
    path = os.path.join(build_dir, CACHE_NAME)
    if not os.path.isfile(path):
        return ""
    prefix = key + ":"
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line.startswith(prefix) and "=" in line:
                return line.split("=", 1)[1].strip()
    return ""


def gui_enabled(build_dir):
    cache = os.path.join(build_dir, CACHE_NAME)
    if not os.path.isfile(cache):
        return False
    return bool(gui_cache_guard.gui_markers(cache))


def probe_env(build_dir=DEV_BUILD_DIR):
    env = dict(os.environ)
    env["MMDM_BUILD_DIR"] = PROBE_DIR
    env["MMDM_PORTABLE_BUILD"] = "OFF"
    env.pop("MMDM_GUI_OFF", None)
    env.pop("MMDM_QT_ROOT", None)
    if gui_enabled(build_dir):
        env["MMDM_QT_ROOT"] = os.environ.get("MMDM_QT_ROOT") or cache_value(build_dir, "MMDM_QT_ROOT")
    else:
        env["MMDM_GUI_OFF"] = "1"
    if not env.get("MMDM_PYTHON_ROOT"):
        env["MMDM_PYTHON_ROOT"] = cache_value(build_dir, "MMDM_PYTHON_ROOT")
    return env


def run_build(env):

    try:
        proc = subprocess.run(BUILD_COMMAND, cwd=ROOT, env=env,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "cannot run %s: %s" % (" ".join(BUILD_COMMAND), exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def sha256_of(path):
    return hashing.sha256_file(path)


def digests(exes, build_dir=PROBE_DIR):
    found = {}
    for name in exes:
        path = os.path.join(build_dir, name)
        if os.path.isfile(path):
            found[name] = sha256_of(path)
    return found


def relink_once(exes, env):
    removed = []
    for name in exes:
        path = os.path.join(PROBE_DIR, name)
        if os.path.isfile(path):
            os.remove(path)
            removed.append(name)
    rc, log = run_build(env)
    if rc != 0:
        log += "\n[INFO] the exes removed this time: %s" % ", ".join(removed)
    return rc, log


def mismatch_lines(first, second):
    lines = []
    for name in sorted(set(first) | set(second)):
        left, right = first.get(name), second.get(name)
        if left is None or right is None:
            lines.append("%s: one of the two runs has no reading (first %s, second %s)"
                         % (name, left or "(no such file)", right or "(no such file)"))
        elif left != right:
            lines.append("%s: the same batch of object files, the two links have **different bytes** (first %s, second %s)"
                         % (name, left, right))
    return lines


def comparison_problems(first, second, required):
    problems = list(mismatch_lines(first, second))
    for name in required:
        if name not in first or name not in second:
            problems.append("%s has no reading in both runs (first has=%r, second has=%r): the criterion did not land on it"
                            % (name, sorted(first), sorted(second)))
    return problems


class TheSameSourceLinksToTheSameBytesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(shutil.rmtree, PROBE_DIR, ignore_errors=True)
        shutil.rmtree(PROBE_DIR, ignore_errors=True)
        cls.env = probe_env()
        cls.judged = [name for name in JUDGED_EXES]
        cls.rc_cold, cls.log_cold = run_build(cls.env)
        cls.first = digests(cls.judged)
        cls.rc_relink, cls.log_relink = relink_once(cls.judged, cls.env)
        cls.second = digests(cls.judged)

    def test_i_the_cold_build_really_compiled_and_linked_the_judged_exes(self):
        self.assertEqual(0, self.rc_cold,
                         "the probe's cold build did not succeed (rc=%s):\n%s" % (self.rc_cold, tail(self.log_cold)))
        self.assertTrue(compiled_objects(self.log_cold),
                        "the cold build compiled not one object: this is not a real build (last 30 lines):\n%s"
                        % tail(self.log_cold))
        cold = linked_exes(self.log_cold)
        self.assertTrue(self.first, "the probe produced not one exe: this reading judges nothing (probe=%s)" % PROBE_DIR)
        self.assertIn(common.CLI_BUILD_NAME.lower(), cold,
                      "the cold build has no link of %s (mise run build itself gets rc=4 without it):\n%s"
                      % (common.CLI_BUILD_NAME, tail(self.log_cold)))
        for name in sorted(self.first):
            self.assertIn(name.lower(), cold,
                          "the cold build has no link of %s, yet it is an artifact of the probe:\n%s"
                          % (name, tail(self.log_cold)))

    def test_ii_the_second_build_only_relinked(self):
        self.assertEqual(0, self.rc_relink,
                         "the relink did not succeed (rc=%s):\n%s" % (self.rc_relink, tail(self.log_relink)))
        rebuilt = compiled_objects(self.log_relink)
        self.assertEqual([], rebuilt,
                         "the relink compiled %d more object files (%s): the two links are then not the same batch of "
                         "object files, and this reading judges nothing about link reproducibility" % (len(rebuilt), ", ".join(rebuilt[:5])))
        relinked = linked_exes(self.log_relink)
        for name in self.judged:
            if name in self.first:
                self.assertIn(name.lower(), relinked,
                              "the relink has no link of %s: nothing happened yet the bytes were compared anyway:\n%s"
                              % (name, tail(self.log_relink)))

    def test_iii_the_two_links_are_byte_identical(self):
        problems = comparison_problems(self.first, self.second, [common.CLI_BUILD_NAME])
        self.assertEqual([], problems,
                         "\n".join(problems)
                         + "\n[INFO] the exes judged: %s; probe = %s"
                         % (", ".join("%s=%s" % (k, v) for k, v in sorted(self.first.items()))
                            or "(not one)", PROBE_DIR))

    def test_iv_the_judgement_can_tell_two_byte_streams_apart(self):
        same = {common.CLI_BUILD_NAME: "a" * 64}
        self.assertEqual([], comparison_problems(same, dict(same), [common.CLI_BUILD_NAME]),
                         "the positive control does not hold: two identical digests were judged red")
        other = {common.CLI_BUILD_NAME: "b" * 64}
        problems = comparison_problems(same, other, [common.CLI_BUILD_NAME])
        joined = "\n".join(problems)
        self.assertTrue(problems, "two different digests were judged the same: this criterion has no resolving power")
        self.assertIn(common.CLI_BUILD_NAME, joined, joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
