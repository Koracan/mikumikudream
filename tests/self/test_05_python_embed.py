#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import portable_support as support   # noqa: E402
from tools.portable import portable_common as common    # noqa: E402
from tools.runtime import python_embed                  # noqa: E402
from tools.runtime import verify_python_pin as pin      # noqa: E402

WRONG_SERIES = "3.13" if pin.PIN_SERIES != "3.13" else "3.12"


def run(argv):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


class ThePinnedArchiveTest(unittest.TestCase):
    def test_the_pin_is_a_series_and_the_shipped_archive_is_a_fact(self):
        self.assertEqual(python_embed.SERIES, pin.PIN_SERIES)
        self.assertEqual(python_embed.abi(), pin.PIN_SERIES,
                         "the ABI in the file name is **derived** (from the pinned series), not a second literal that can drift")
        self.assertEqual(python_embed.series_of(python_embed.SHIPPED_VERSION), pin.PIN_SERIES,
                         "the copy we ship (%s) must belong to the pinned series (%s)"
                         % (python_embed.SHIPPED_VERSION, pin.PIN_SERIES))
        if not python_embed.IS_WINDOWS:
            # 本平台发的是 CPython 前缀，不是 embeddable 归档：哈希与发布页是归档的两个事实，共享库名是这里的那一个。
            self.assertEqual(python_embed.shared_library_name(), "libpython%s.so.1.0" % pin.PIN_SERIES,
                             "the shared library a package ships is derived from the pinned series too")
            return

    def test_the_archive_on_disk_matches_the_published_hash(self):
        archive = support.require_python_embed(self)
        rc, lines = python_embed.check_archive(archive)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        if python_embed.IS_WINDOWS:
            self.assertIn(python_embed.PUBLISHED_SHA256, blob)
        else:
            self.assertIn(python_embed.shared_library_name(), blob,
                          "the reading of a prefix names the shared library the exe will import")
        self.assertIn(python_embed.SHIPPED_VERSION, blob)

class TheLayoutRuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="t02-embed-")
        cls.archive = None
        try:
            cls.archive = python_embed.require()
        except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken):
            cls.archive = None

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        if self.archive is None:
            support.require_python_embed(self)

    def test_the_runtime_goes_into_python_as_a_whole(self):
        stage = os.path.join(self.tmp, "stage")
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        python_embed.stage_runtime(stage, self.archive)
        if not python_embed.IS_WINDOWS:
            self.assertTrue(os.path.isfile(os.path.join(
                stage, python_embed.PYTHON_DIR_NAME, "lib", python_embed.shared_library_name())),
                "the shared library the exe imports is missing from python/lib")
            for name in ("%s/lib/python%s/os.py" % (python_embed.PYTHON_DIR_NAME, pin.PIN_SERIES),
                         "%s/LICENSE.txt" % python_embed.PYTHON_DIR_NAME):
                self.assertTrue(os.path.isfile(os.path.join(stage, name.replace("/", os.sep))),
                                "the staged runtime is missing %s" % name)
            rc, lines = python_embed.check_package_runtime(stage)
            self.assertEqual(rc, 0, "\n".join(lines))
            return
        python_dir = os.path.join(stage, python_embed.PYTHON_DIR_NAME)
        for name in python_embed.runtime_dll_names():
            self.assertTrue(os.path.isfile(os.path.join(python_dir, name)),
                            "%s is an import of the programs, and the manifest lets the loader resolve it out of"
                            " python/" % name)
        manifest = os.path.join(stage, common.assembly_manifest_rel(common.PYTHON_DIR).replace("/", os.sep))
        self.assertTrue(os.path.isfile(manifest),
                        "python/ lacks its private assembly manifest: %s" % manifest)
        with open(manifest, encoding="utf-8") as handle:
            manifest_text = handle.read()
        for name in python_embed.runtime_dll_names():
            self.assertIn(name, manifest_text, "%s is missing from python/python.manifest" % name)
        self.assertEqual([rel for rel in common.walk_files(stage) if "/" not in rel], [],
                         "nothing of the runtime lands beside the exe: its manifest declares the dependency on"
                         " the python assembly")
        for name in (python_embed.pth_name(), python_embed.zip_name(), "LICENSE.txt"):
            self.assertTrue(os.path.isfile(os.path.join(stage, "python", name)),
                            "python/ is missing %s" % name)
        self.assertTrue(os.path.isfile(os.path.join(stage, "python", "vcruntime140.dll")),
                        "the vcruntime shipped inside the embeddable package has to be kept as it is (the de-duplication is judged by the ticket 04 step)")

    def test_the_extracted_runtime_is_judged_by_series_against_the_pin(self):
        if not python_embed.IS_WINDOWS:
            # 本平台的运行时是原地那份前缀：判它的是同一个 pin 校验器，按系列对账，另一系列要被点名。
            rc, lines = python_embed.check_prefix(self.archive)
            blob = "\n".join(lines)
            self.assertEqual(rc, 0, blob)
            rc, same = pin.check(root=self.archive, quiet=True)
            self.assertEqual(rc, 0, "\n".join(same))
            rc, wrong = pin.check(root=self.archive, expect=WRONG_SERIES, quiet=True)
            blob = "\n".join(wrong)
            self.assertEqual(rc, 1, blob)
            return
        stage = os.path.join(self.tmp, "runtime")
        shutil.rmtree(stage, ignore_errors=True)
        python_embed.unpack(self.archive, stage)
        rc, lines = python_embed.check_extracted(stage)
        blob = "\n".join(lines)
        self.assertEqual(rc, 0, blob)
        rc, lines = python_embed.check_extracted_version(stage, pin.PIN_SERIES + ".5")
        self.assertEqual(rc, 0, "another patch of the same series has to be let through (that is a fact, not a judgement):\n"
                         + "\n".join(lines))
        rc, lines = python_embed.check_extracted_version(stage, WRONG_SERIES)
        blob = "\n".join(lines)
        self.assertEqual(rc, 1, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
