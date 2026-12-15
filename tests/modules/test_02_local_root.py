#!/usr/bin/env python3
# SELF-TEST-MODULE: tools/common/local_root.py -- the main checkout .local and the asset overrides
import contextlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth as gt  # noqa: E402
from tools.common import local_root  # noqa: E402
from tools.runtime import pyside6_wheels  # noqa: E402
from tools.runtime import python_embed  # noqa: E402

OVERRIDES = (gt.TDA_MIKU_ENV, gt.LAMB_FILE_ENV, python_embed.FILE_ENV,
             pyside6_wheels.WHEEL_DIR_ENV, gt.CI_ENV, "MMDM_TDA_DIR", "MMDM_LAMB_DIR")


@contextlib.contextmanager
def env(**values):
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def clean_env(**values):
    merged = {name: None for name in OVERRIDES}
    merged.update(values)
    return env(**merged)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def same(left, right):
    return os.path.normcase(os.path.abspath(os.fspath(left))) == os.path.normcase(os.path.abspath(os.fspath(right)))


class TheLocalDirTest(unittest.TestCase):

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="t02-local-")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)

    def test_a_tree_git_cannot_answer_for_is_its_own_local(self):
        with clean_env():
            resolved = local_root.local_dir(self.base)
        self.assertIsInstance(resolved, pathlib.Path)
        self.assertTrue(same(resolved, os.path.join(self.base, ".local")), resolved)

    def test_a_real_linked_worktree_resolves_to_the_main_checkouts_local(self):
        main = os.path.join(self.base, "real-main")
        worktree = os.path.join(self.base, "real-wt")
        os.makedirs(main)
        subprocess.run(["git", "init", "-q"], cwd=main, check=True)
        subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                        "commit", "--allow-empty", "-q", "-m", "x"], cwd=main, check=True)
        subprocess.run(["git", "worktree", "add", "-q", worktree, "-b", "side"], cwd=main, check=True)
        with clean_env():
            self.assertTrue(same(local_root.local_dir(worktree), os.path.join(main, ".local")),
                            "the worktree shares the main checkout's .local whatever spelling git answers with")


def fake_git(stdout="", rc=0, raises=None):
    def runner(command, **kwargs):
        if raises is not None:
            raise raises
        return subprocess.CompletedProcess(command, rc, stdout=stdout, stderr="")
    return runner


class TheCheckoutRootTest(unittest.TestCase):

    def setUp(self):
        self.anchor = tempfile.mkdtemp(prefix="t02-git-")
        self.addCleanup(shutil.rmtree, self.anchor, ignore_errors=True)

    def test_an_absolute_git_common_dir_of_a_linked_worktree_gives_the_main_checkout(self):
        main = os.path.join(self.anchor, "main")
        os.makedirs(os.path.join(main, ".git"))
        runner = fake_git("%s\n%s\n" % (self.anchor, os.path.join(main, ".git").replace("\\", "/")))
        self.assertEqual(local_root.checkout_root(self.anchor, runner=runner), main)

    def test_a_relative_git_common_dir_is_resolved_against_the_anchor(self):
        main = os.path.join(self.anchor, "main")
        os.makedirs(os.path.join(main, ".git"))
        runner = fake_git("%s\n%s\n" % (self.anchor, os.path.join("main", ".git")))
        self.assertEqual(local_root.checkout_root(self.anchor, runner=runner), main)

    def test_a_tree_that_is_not_its_own_toplevel_is_its_own_root(self):
        runner = fake_git("%s\n%s\n" % (os.path.dirname(self.anchor), ".git"))
        self.assertEqual(local_root.checkout_root(self.anchor, runner=runner), self.anchor)

    def test_no_usable_git_answer_leaves_the_tree_itself(self):
        for runner in (fake_git(raises=OSError("no git")),
                       fake_git(rc=128),
                       fake_git("%s\n" % self.anchor),
                       fake_git("%s\n%s\n" % (self.anchor, os.path.join(self.anchor, ".git", "modules", "sub")))):
            with self.subTest(runner=runner):
                self.assertEqual(local_root.checkout_root(self.anchor, runner=runner), self.anchor)


class TheRealLayoutTest(unittest.TestCase):
    def test_this_trees_local_dir_is_the_main_checkout_local(self):
        main = local_root.checkout_root(ROOT)
        self.assertTrue(os.path.isdir(os.path.join(main, ".git")),
                        "the .git of the main checkout root must be a directory (it is a file in a worktree): %s"
                        % main)
        self.assertTrue(same(local_root.local_dir(ROOT), os.path.join(main, ".local")),
                        ".local is shared through the main checkout: %s" % local_root.local_dir(ROOT))


class TheAssetOverridesTest(unittest.TestCase):

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="t02-override-")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)

    def test_an_explicit_file_override_is_authoritative_and_never_falls_back(self):
        auto = os.path.join(self.base, ".local", "tda", "miku.pmx")
        write(auto, b"automatic pmx\n")
        given = os.path.join(self.base, "given.pmx")
        write(given, b"explicit pmx\n")
        with clean_env(**{gt.TDA_MIKU_ENV: given}):
            self.assertEqual(gt.require_miku(anchor=self.base), given)
        missing = os.path.join(self.base, "no-such-miku.pmx")
        with clean_env(**{gt.TDA_MIKU_ENV: missing}):
            self.assertIsNone(gt.miku_path(anchor=self.base),
                              "an explicit override that is missing must not fall back to .local/tda")
            with self.assertRaises(gt.RequiredAssetMissing):
                gt.require_miku(anchor=self.base)
        with clean_env():
            self.assertEqual(gt.require_miku(anchor=self.base), auto)

    def test_the_tda_and_lamb_directory_overrides_are_gone(self):
        auto_miku = os.path.join(self.base, ".local", "tda", "miku.pmx")
        auto_lamb = os.path.join(self.base, ".local", "lamb", "lamb-long.vmd")
        write(auto_miku, b"automatic pmx\n")
        write(auto_lamb, b"automatic vmd\n")
        other = os.path.join(self.base, "elsewhere")
        write(os.path.join(other, "miku.pmx"), b"explicit pmx\n")
        write(os.path.join(other, "lamb-long.vmd"), b"explicit vmd\n")
        with clean_env(MMDM_TDA_DIR=other, MMDM_LAMB_DIR=other):
            self.assertEqual(gt.require_miku(anchor=self.base), auto_miku)
            self.assertEqual(gt.require_lamb(anchor=self.base), auto_lamb)

    def test_an_explicit_lamb_file_override_is_authoritative_and_never_falls_back(self):
        auto = os.path.join(self.base, ".local", "lamb", "lamb-long.vmd")
        write(auto, b"automatic vmd\n")
        given = os.path.join(self.base, "given.vmd")
        write(given, b"explicit vmd\n")
        with clean_env(**{gt.LAMB_FILE_ENV: given}):
            self.assertEqual(gt.require_lamb(anchor=self.base), given)
        missing = os.path.join(self.base, "no-such-lamb.vmd")
        with clean_env(**{gt.LAMB_FILE_ENV: missing}):
            self.assertIsNone(gt.lamb_path(anchor=self.base))
            with self.assertRaises(gt.RequiredAssetMissing):
                gt.require_lamb(anchor=self.base)
        with clean_env():
            self.assertEqual(gt.require_lamb(anchor=self.base), auto)

    def test_the_embed_archive_and_the_wheel_directory_live_in_the_main_checkout_local(self):
        auto_zip = python_embed.default_archive(anchor=self.base)
        self.assertTrue(same(auto_zip, os.path.join(self.base, ".local", "embed", python_embed.ARCHIVE_NAME)),
                        auto_zip)
        with clean_env():
            path, why = python_embed.locate(anchor=self.base)
            self.assertIsNone(path)
            self.assertIn(os.fspath(auto_zip), why)
        write(os.fspath(auto_zip), b"zip\n")
        given = os.path.join(self.base, "given.zip")
        write(given, b"explicit zip\n")
        with clean_env(**{python_embed.FILE_ENV: given}):
            self.assertEqual(python_embed.locate(anchor=self.base)[0], given)
        missing = os.path.join(self.base, "no-such.zip")
        with clean_env(**{python_embed.FILE_ENV: missing}):
            path, why = python_embed.locate(anchor=self.base)
            self.assertIsNone(path, "an explicit zip that is missing must not fall back to .local/embed")
            self.assertIn(missing, why)
        self.assertTrue(same(pyside6_wheels.wheel_dir(anchor=self.base),
                             os.path.join(self.base, ".local", "pyside6")))
        wheels = os.path.join(self.base, "wheels-elsewhere")
        with clean_env(**{pyside6_wheels.WHEEL_DIR_ENV: wheels}):
            self.assertTrue(same(pyside6_wheels.wheel_dir(anchor=self.base), wheels))
        with clean_env():
            self.assertTrue(same(pyside6_wheels.wheel_dir(anchor=self.base),
                                 os.path.join(self.base, ".local", "pyside6")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
