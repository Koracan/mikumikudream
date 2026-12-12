#!/usr/bin/env python3
"""The build output carries the repository's plugins directory whole."""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import portable_common as common   # noqa: E402

BUILD = os.path.join(ROOT, "build")
SOURCE = os.path.join(ROOT, common.APP_PLUGIN_DIR)
COPIED = os.path.join(BUILD, common.APP_PLUGIN_DIR)


def the_build_products_are_there():
    return os.path.isfile(os.path.join(BUILD, common.CLI_BUILD_NAME))


def skipped_because_nothing_was_built():
    return ("the build products are not there: %s is missing, so this tree was never built and build/%s is not"
            " supposed to exist yet\n"
            "  paths searched: %s, %s\n"
            "  fetch back with: mise run build (mise run test builds first; only a bare python run needs this)"
            % (os.path.join(BUILD, common.CLI_BUILD_NAME), common.APP_PLUGIN_DIR, BUILD, COPIED))


def the_files(root):
    """一份目录里的文件，跳过解释器自己写的字节码（它们不是仓库里的东西）。"""
    found = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name != "__pycache__"]
        for name in filenames:
            if name.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, name)
            found[os.path.relpath(full, root).replace(os.sep, "/")] = full
    return found


class TheBuildOutputIsTheWholeDirectoryTest(unittest.TestCase):

    def test_the_build_output_holds_every_file_of_the_repository_directory(self):
        if not the_build_products_are_there():
            raise unittest.SkipTest(skipped_because_nothing_was_built())
        source = the_files(SOURCE)
        self.assertTrue(source, "the repository's %s holds not one file (looked in %s): the build has nothing to copy"
                        % (common.APP_PLUGIN_DIR, SOURCE))
        copied = the_files(COPIED)
        self.assertEqual(sorted(source), sorted(copied),
                         "build/%s is not the whole repository directory: %s was built from %s"
                         % (common.APP_PLUGIN_DIR, COPIED, SOURCE))
        for rel in sorted(source):
            self.assertEqual(common.sha256_file(copied[rel]), common.sha256_file(source[rel]),
                             "build/%s/%s is not the bytes of %s" % (common.APP_PLUGIN_DIR, rel, source[rel]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
