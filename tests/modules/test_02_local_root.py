#!/usr/bin/env python3
# SELF-TEST-MODULE: tools/common/local_root.py -- the repository root and where .local assets are found
import contextlib
import os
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
from tools.common import local_root         # noqa: E402
from tools.vendor import vendor_refs        # noqa: E402
from tools.runtime import verify_qt          # noqa: E402

QT_SUB = ("qt", verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
QT_PROBE = tuple(verify_qt.QT_PROBE_FILE.split("/"))
ALL_OVERRIDES = tuple(local_root.OVERRIDE_ENVS.values()) + (
    "MMDM_TDA_MIKU", "MMDM_LAMB_FILE", "MMDM_PYTHON_EMBED_ZIP")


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


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


class TheSingleAutomaticCandidateTest(unittest.TestCase):

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="t02-local-")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)

    def test_without_an_override_the_only_candidate_is_the_repository_root_local(self):
        target = os.path.join(self.base, ".local", "tda", "miku.pmx")
        with env(**{name: None for name in ALL_OVERRIDES}):
            cands = local_root.candidates(("tda", "miku.pmx"), repo=self.base)
            self.assertEqual(len(cands), 1, cands)
            self.assertEqual(cands[0][1], target)
            self.assertIn("(missing)", local_root.render(cands))
            self.assertIsNone(local_root.local_root(("tda", "miku.pmx"), repo=self.base,
                                                    exists=os.path.isfile))
            write(target, b"fake pmx\n")
            self.assertEqual(
                local_root.local_root(("tda", "miku.pmx"), repo=self.base, exists=os.path.isfile),
                target)
            self.assertIsNone(
                local_root.local_root(("tda", "miku.pmx"), repo=self.base),
                "the default existence check is isdir => miku.pmx is a file, so it does not count as a hit")

    def test_an_explicit_override_is_authoritative_and_never_falls_back(self):
        explicit = os.path.join(self.base, "explicit")
        missing = os.path.join(self.base, "no-such-tda")
        write(os.path.join(explicit, "tda", "miku.pmx"), b"explicit pmx\n")
        write(os.path.join(self.base, ".local", "tda", "miku.pmx"), b"automatic pmx\n")
        with env(MMDM_TDA_DIR=os.path.join(explicit, "tda")):
            self.assertEqual(gt.require_miku(anchor=self.base),
                             os.path.join(explicit, "tda", "miku.pmx"))
            self.assertTrue(local_root.site(("tda", "miku.pmx"), repo=self.base).candidates[0][0]
                            .startswith("$"))
        with env(MMDM_TDA_DIR=missing):
            site = local_root.site(("tda", "miku.pmx"), repo=self.base, exists=os.path.isfile)
            self.assertIsNone(site.root)
            self.assertEqual(site.override, os.path.abspath(missing))
            with self.assertRaises(gt.RequiredAssetMissing):
                gt.require_miku(anchor=self.base)

    def test_every_locator_reads_the_same_candidates(self):
        explicit = os.path.join(self.base, "explicit")
        os.makedirs(os.path.join(explicit, "vendor", "nanoem"))
        write(os.path.join(explicit, "vendor", "nanoem", "README.md"), b"x\n")
        write(os.path.join(explicit, *QT_SUB, *QT_PROBE), b"fake qt core\n")
        values = {"MMDM_VENDOR_DIR": os.path.join(explicit, "vendor"),
                  "MMDM_QT_ROOT": os.path.join(explicit, *QT_SUB)}
        with env(**values):
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.base),
                             os.path.join(explicit, "vendor", "nanoem"))
            self.assertEqual(verify_qt.qt_root_auto(anchor=self.base)[0],
                             os.path.join(explicit, *QT_SUB))
            self.assertTrue(vendor_refs.vendor_site(self.base).candidates[0][0].startswith("$"))
            self.assertTrue(verify_qt.qt_candidates(anchor=self.base)[0][0].startswith("$"))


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

    def test_a_real_linked_worktree_resolves_to_its_main_checkout(self):
        main = os.path.join(self.anchor, "real-main")
        worktree = os.path.join(self.anchor, "real-wt")
        os.makedirs(main)
        subprocess.run(["git", "init", "-q"], cwd=main, check=True)
        subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                        "commit", "--allow-empty", "-q", "-m", "x"], cwd=main, check=True)
        subprocess.run(["git", "worktree", "add", "-q", worktree, "-b", "side"], cwd=main, check=True)
        self.assertTrue(os.path.samefile(local_root.checkout_root(worktree), main),
                        "the worktree must resolve to the main checkout itself, whatever spelling git answers with")


class TheRealLayoutTest(unittest.TestCase):
    def test_the_main_checkout_of_this_tree_resolves(self):
        main = local_root.checkout_root(ROOT)
        self.assertTrue(os.path.isdir(os.path.join(main, ".git")),
                        "the .git of the main checkout root must be a directory (it is a file in a worktree): %s"
                        % main)


if __name__ == "__main__":
    unittest.main(verbosity=2)
