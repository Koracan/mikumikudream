#!/usr/bin/env python3
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.runtime import deploy_crt              # noqa: E402
from tools.portable import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
from tools.runtime import python_embed            # noqa: E402

if not common.IS_WINDOWS:
    # 这一份的主语是 MSVC 的 app-local 运行库：Windows 上它随包（一个签名一份、版本不旧于工具集），
    # POSIX 上没有这回事（glibc 与 libstdc++ 来自发行版，包里没有第二份，见 docs/build/portable.md）。
    raise unittest.SkipTest("this module's subject is the app-local MSVC runtime on Windows; this platform has no "
                            "such thing (the C/C++ runtime comes from the distribution)")


class TheRedistSourceTest(unittest.TestCase):
    def test_the_source_dir_exists_and_the_version_rule_holds(self):
        crt_dir, label, toolset = support.require_crt(self)
        versions = deploy_crt.file_versions(crt_dir)
        rc, lines = deploy_crt.check_version_rule(versions, toolset)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn(toolset, blob)
        for name in common.CRT_FILES:
            self.assertTrue(os.path.isfile(os.path.join(crt_dir, name)), name)


class ThePackageCarriesExactlyOneCrtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.package, _blob = support.package(cls)

    def test_every_vcruntime_name_appears_exactly_once(self):
        rc, lines = deploy_crt.check_single_vcruntime(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_newer_copy_is_the_one_that_survived(self):
        crt_dir, _label, _toolset = support.require_crt(self)
        for name in ("vcruntime140.dll", "vcruntime140_1.dll"):
            packaged = os.path.join(self.package, name)
            self.assertTrue(os.path.isfile(packaged), "%s is not at the package root" % name)
            kept = deploy_crt.parse_version(python_embed.dll_file_version(packaged))
            redist = deploy_crt.parse_version(
                python_embed.dll_file_version(os.path.join(crt_dir, name)))
            self.assertEqual(kept, redist, "the survivor has to be the toolset copy (%s)" % name)
            self.assertFalse(os.path.isfile(os.path.join(self.package, common.PYTHON_DIR, name)),
                             "python/%s has to be dropped by the dedup (two copies with the same name cannot both be loaded)" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
