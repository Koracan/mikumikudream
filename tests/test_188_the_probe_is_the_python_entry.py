#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（每一次都是 python 入口的一次启动），所以它在
#   tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""探针并进 python 入口（票 13）：驱动一扇窗口只剩这一条路。

判四件事。四件读的都是产品自报的读数（退出码 + 它自己印的那几行），不读 src/ 下的任何文本、
不取时间、也不看这台机器当时有多忙：

一、"没有这个入口"那一档：拿退役的入口名来调用，rc=2，产品点名它，而且一个 [STEP] 都不印；那个名字也
   不在 --help 的入口清单里。
二、截图与 profile 那两条判据在新入口上仍然红得起来：--shot 的路径写空、--profile 换一个不存在的名字，
   各红一次并点名（rc=2，什么都没跑）。
三、几条进程级读数（key widgets / 菜单状态 / i18n / i18n tips）仍从这个入口印出来：一条读数一条判据，
   少了哪一条，红的那一条就点名它。
四、这些判据有牙：把那一行从这一跑自己的输出里抹掉，对应的那条判据必须红并点名它（材料取自今天这一跑
   自己，所以它不需要改产品就永远在场）。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t188-the-probe-is-the-python-entry")

ENTRY = "python"
#: 退役的入口名：入口表里已经没有它，拿它来调用走"没有这个入口"那一档。
REMOVED_ENTRY = "window_probe"
PROFILE = "none"
NO_SUCH_PROFILE = "t188-no-such-profile-name"
SCRIPT = "print('SCRIPT_RAN', 1 + 1)\n"


def write_script(name, source):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def run_entry(*argv):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe] + list(argv), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(proc, limit=3000):
    return text_of(proc)[-limit:]


#: 那几条进程级读数：名字（红的时候点名用）、它那一行的形状。形状取自产品今天印的那几行，不是另抄一份语法。
THE_READINGS = (
    ("key widgets",
     re.compile(r"^\[INFO\] gui window probe: platform=\S+ window=\d+x\d+ viewport=\d+x\d+ "
                r"key widgets=\d+/\d+ menus=\S+", re.M)),
    ("menu state",
     re.compile(r"^\[MENU\] window menu rows=\d+ operator=\d+ script=\d+ window=\d+", re.M)),
    ("i18n",
     re.compile(r"^\[I18N\] window i18n: language=\S+ requested=\S* locale=\S* fallback=\S* "
                r"catalog=(?:loaded|missing) entries=\d+ skipped=\d+", re.M)),
    ("i18n tips",
     re.compile(r"^\[I18N\] window i18n tip mmdm_action_\S+=", re.M)),
)


def missing_reading(blob, name, pattern):
    """空串 = 这条读数在；否则点名少了哪一条。"""
    if pattern.search(blob or ""):
        return ""
    return ("the %s reading is not in this entry's output any more: the merged entry has to print the same "
            "process-level lines the probe printed" % name)


_READING_RUN = {}


def the_reading_run():
    if "run" not in _READING_RUN:
        _READING_RUN["run"] = run_entry(ENTRY, "--profile", PROFILE, "--script",
                                        write_script("t188-readings.py", SCRIPT))
    return _READING_RUN["run"]


class TheRemovedEntryNameIsNotAnEntryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_entry(REMOVED_ENTRY, "--script", write_script("t188-by-the-old-name.py", SCRIPT))
        cls.listed = run_entry("--help")

    def test_the_removed_entry_name_is_no_entry_any_more(self):
        blob = fold(self.proc)
        self.assertEqual(self.proc.returncode, 2,
                         "the removed entry name did not end in the refusal code (rc=%d): %s"
                         % (self.proc.returncode, blob))
        self.assertIn(REMOVED_ENTRY, blob,
                      "the refusal does not name the entry name it was given, so a reader cannot tell a"
                      " removed entry from a typo: %s" % blob)
        self.assertIn("no entry named", blob,
                      "the removed entry name did not end in the 'no such entry' tier: %s" % blob)
        self.assertEqual(self.proc.stdout, "",
                         "the refusal means nothing was done: stdout must not carry half a run\n%s"
                         % self.proc.stdout)
        self.assertNotIn("[STEP]", blob, "a removed entry name still ran something: %s" % blob)

    def test_the_removed_entry_name_is_not_in_the_entry_list(self):
        listing = self.listed.stdout or ""
        self.assertEqual(self.listed.returncode, 0, fold(self.listed))
        self.assertIn("entries:", listing, fold(self.listed))
        self.assertNotIn(REMOVED_ENTRY, listing,
                         "the removed entry name is still in the entry list of --help:\n%s" % listing)


class TheScreenshotAndProfileArmsAreStillRedTest(unittest.TestCase):

    def test_a_shot_path_that_is_empty_is_refused_by_name(self):
        proc = run_entry(ENTRY, "--profile", PROFILE, "--script",
                         write_script("t188-empty-shot.py", SCRIPT), "--shot", "")
        blob = fold(proc)
        self.assertEqual(proc.returncode, 2, "an empty --shot path was not refused by the entry (rc=%d): %s"
                         % (proc.returncode, blob))
        self.assertIn("--shot", blob, "the refusal does not name the parameter that did not work out: %s" % blob)
        self.assertIn("nothing was done", blob, blob)
        self.assertNotIn("[STEP]", (proc.stdout or ""),
                         "a refused --shot printed a [STEP] line: something ran after all:\n%s"
                         % (proc.stdout or ""))

    def test_a_profile_name_that_does_not_exist_is_refused_by_name(self):
        proc = run_entry(ENTRY, "--profile", NO_SUCH_PROFILE, "--script",
                         write_script("t188-no-such-profile.py", SCRIPT))
        blob = fold(proc)
        self.assertEqual(proc.returncode, 2, "a profile name that does not exist was not refused (rc=%d): %s"
                         % (proc.returncode, blob))
        self.assertIn(NO_SUCH_PROFILE, blob,
                      "the refusal does not name the profile it was given, so a mistyped name would look like a"
                      " missing feature: %s" % blob)
        self.assertIn("--profile", blob, "the refusal does not name the parameter: %s" % blob)
        self.assertNotIn("[STEP]", (proc.stdout or ""),
                         "a refused --profile printed a [STEP] line: something ran after all:\n%s"
                         % (proc.stdout or ""))


class TheProcessReadingsAreStillPrintedTest(unittest.TestCase):
    """那几条进程级读数仍从这个入口印出来：一条读数一条判据，红了就点名少的是哪一条。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = the_reading_run()
        cls.blob = cls.proc.stdout or ""

    def test_the_run_itself_is_green(self):
        self.assertEqual(self.proc.returncode, 0, fold(self.proc))

    def check_one(self, name, pattern):
        problems = missing_reading(self.blob, name, pattern)
        self.assertEqual(problems, "",
                         "%s\n%s" % (problems, fold(self.proc)))

    def test_the_key_widget_reading_is_still_printed(self):
        self.check_one(*[row for row in THE_READINGS if row[0] == "key widgets"][0])

    def test_the_menu_state_reading_is_still_printed(self):
        self.check_one(*[row for row in THE_READINGS if row[0] == "menu state"][0])

    def test_the_i18n_reading_is_still_printed(self):
        self.check_one(*[row for row in THE_READINGS if row[0] == "i18n"][0])

    def test_the_i18n_tip_reading_is_still_printed(self):
        self.check_one(*[row for row in THE_READINGS if row[0] == "i18n tips"][0])


class TheReadingJudgementHasTeethTest(unittest.TestCase):
    """反证：把某一条读数从这一跑自己的输出里抹掉，点名它的那条判据必须红（材料取自今天这一跑自己）。"""

    @classmethod
    def setUpClass(cls):
        cls.blob = the_reading_run().stdout or ""

    def test_every_reading_is_there_before_anything_is_removed(self):
        for name, pattern in THE_READINGS:
            with self.subTest(reading=name):
                self.assertEqual(missing_reading(self.blob, name, pattern), "",
                                 "the %s reading is not in this run at all: this counter-proof would spin on"
                                 " nothing:\n%s" % (name, self.blob[-3000:]))

    def test_dropping_one_reading_turns_exactly_that_judgement_red(self):
        for name, pattern in THE_READINGS:
            with self.subTest(reading=name):
                kept = [line for line in self.blob.splitlines() if not pattern.match(line)]
                self.assertEqual(len(kept), len(self.blob.splitlines()) - len(
                    [line for line in self.blob.splitlines() if pattern.match(line)]))
                doctored = "\n".join(kept)
                problems = missing_reading(doctored, name, pattern)
                self.assertTrue(problems, "removing the %s line from this run's own output left that judgement"
                                          " green => it cannot tell the line is gone" % name)
                self.assertIn(name, problems,
                              "the red does not name which reading went missing: %s" % problems)
                for other, other_pattern in THE_READINGS:
                    if other == name:
                        continue
                    self.assertEqual(missing_reading(doctored, other, other_pattern), "",
                                     "removing the %s reading also turned the %s judgement red: the two"
                                     " judgements are not one reading each" % (name, other))


if __name__ == "__main__":
    unittest.main(verbosity=2)
