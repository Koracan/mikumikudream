#!/usr/bin/env python3
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import dsh_root          # noqa: E402
import ground_truth as gt  # noqa: E402
import vendor_refs       # noqa: E402
import verify_qt         # noqa: E402

QT_SUB = ("qt", verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
RESOURCES = (
    ("tda", ("tda", "miku.pmx")),
    ("vendor", ("vendor",)),
    ("qt", QT_SUB),
    ("ground", ("ground",)),
)
ALL_OVERRIDES = ("MMDM_TDA_MIKU", "MMDM_TDA_DIR", "MMDM_VENDOR_DIR", "MMDM_QT_ROOT",
                 "MMDM_GROUND_DIR")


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


@contextlib.contextmanager
def auto_env(main_root):
    values = {name: None for name in ALL_OVERRIDES}
    values[dsh_root.MAIN_ROOT_ENV] = main_root
    with env(**values):
        yield


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


GROUND = ("ground",)
GROUND_SAMPLE = ("ground", "sample.vmd")


def ground_file(anchor):
    """`.dsh/ground/sample.vmd` 的路径（解析到的那条资源根 + 文件名，与旧 require() 同形状）。"""
    resolved = dsh_root.site(GROUND, anchor=anchor)
    return os.path.join(resolved.root, GROUND_SAMPLE[-1]) if resolved.root else None


def ground_message(anchor):
    """ground 那条资源的候选表与结论，形状与 vendor / qt 那两个定位器的消息同族。"""
    resolved = dsh_root.site(GROUND, anchor=anchor)
    return ("%s; candidates searched (in lookup order): %s%s"
            % (resolved.root or "not found", resolved.render(), resolved.main_note()))


def first_automatic(cands):
    for label, path in cands:
        if not label.startswith("$"):
            return label, path
    raise AssertionError("the candidate list carries no automatic candidate at all: %r" % (cands,))


def build_tree(base):
    main = os.path.join(base, "main")
    wt = os.path.join(base, "wt")
    for root in (main, wt):
        write(os.path.join(root, ".dsh", "tda", "miku.pmx"), b"fake pmx\n")
        os.makedirs(os.path.join(root, ".dsh", "vendor", "nanoem"), exist_ok=True)
        os.makedirs(os.path.join(root, ".dsh", *QT_SUB, "bin"), exist_ok=True)
        write(os.path.join(root, ".dsh", "ground", "sample.vmd"), b"fake vmd\n")
    return main, wt


def fake_git(stdout="", rc=0, stderr="", raises=None):
    def runner(command, **kwargs):
        if raises is not None:
            raise raises
        return subprocess.CompletedProcess(command, rc, stdout=stdout, stderr=stderr)
    return runner


class WorktreeOutsideTheRepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="t47-dsh-root-")
        cls.main, cls.wt = build_tree(cls.base)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_ground_and_miku_resolve_to_the_main_checkout(self):
        with auto_env(self.main):
            self.assertEqual(ground_file(self.wt),
                             os.path.join(self.main, ".dsh", "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(self.main, ".dsh", "tda", "miku.pmx"))
            self.assertTrue(dsh_root.site(GROUND, anchor=self.wt).found)
            self.assertIn("main checkout", dsh_root.site(GROUND, anchor=self.wt).candidates[0][0])

    def test_vendor_resolves_to_the_main_checkout(self):
        with auto_env(self.main):
            resolved = vendor_refs.vendor_site(self.wt)
            self.assertEqual(resolved.root, os.path.join(self.main, ".dsh", "vendor"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(self.main, ".dsh", "vendor", "nanoem"))

    def test_qt_resolves_to_the_main_checkout(self):
        with auto_env(self.main):
            auto, label = verify_qt.qt_root_auto(anchor=self.wt)
            self.assertEqual(auto, os.path.join(self.main, ".dsh", *QT_SUB))
            self.assertIn("main checkout", label)
            self.assertEqual(first_automatic(verify_qt.qt_candidates(anchor=self.wt))[1],
                             os.path.join(self.main, ".dsh", *QT_SUB))

    def test_every_message_lists_the_main_checkout_as_the_first_automatic_candidate(self):
        with auto_env(self.main):
            described = [
                ("tda", gt._describe_miku_candidates(self.wt)),
                ("vendor", vendor_refs.vendor_site(self.wt).describe()),
                ("qt", dsh_root.render(verify_qt.qt_candidates(anchor=self.wt))),
                ("ground", ground_message(self.wt)),
            ]
            by_name = dict(RESOURCES)
            for name, text in described:
                main_path = os.path.join(self.main, ".dsh", *by_name[name])
                anchor_path = os.path.join(self.wt, ".dsh", *by_name[name])
                self.assertIn(main_path, text, "the message of %s does not carry the main-checkout candidate: %s" % (name, text))
                self.assertIn(anchor_path, text, "the message of %s does not carry the anchor candidate: %s" % (name, text))
                self.assertLess(text.index(main_path), text.index(anchor_path),
                                "in the message of %s the main checkout must come before the anchor: %s" % (name, text))
            for name, parts in RESOURCES:
                cands = dsh_root.candidates(parts, anchor=self.wt)
                label, path = first_automatic(cands)
                self.assertEqual(path, os.path.join(self.main, ".dsh", *parts),
                                 "the first automatic candidate of %s must be the main checkout" % name)
                self.assertIn("main checkout", label)

    def test_the_explicit_override_still_beats_the_main_checkout_candidate(self):
        explicit = os.path.join(self.base, "explicit")
        write(os.path.join(explicit, "tda", "miku.pmx"), b"explicit pmx\n")
        os.makedirs(os.path.join(explicit, "vendor", "nanoem"), exist_ok=True)
        os.makedirs(os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                 verify_qt.QT_DIR_NAME, "bin"), exist_ok=True)
        write(os.path.join(explicit, "ground", "sample.vmd"), b"explicit vmd\n")
        values = {
            dsh_root.MAIN_ROOT_ENV: self.main,
            "MMDM_TDA_DIR": os.path.join(explicit, "tda"),
            "MMDM_VENDOR_DIR": os.path.join(explicit, "vendor"),
            "MMDM_QT_ROOT": os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                         verify_qt.QT_DIR_NAME),
            "MMDM_GROUND_DIR": os.path.join(explicit, "ground"),
        }
        with env(**values):
            self.assertEqual(ground_file(self.wt),
                             os.path.join(explicit, "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(explicit, "tda", "miku.pmx"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(explicit, "vendor", "nanoem"))
            self.assertEqual(verify_qt.qt_root_auto(anchor=self.wt)[0],
                             os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                          verify_qt.QT_DIR_NAME))
            self.assertTrue(dsh_root.site(GROUND, anchor=self.wt).candidates[0][0].startswith("$"))
            self.assertTrue(vendor_refs.vendor_site(self.wt).candidates[0][0].startswith("$"))
            self.assertTrue(verify_qt.qt_candidates(anchor=self.wt)[0][0].startswith("$"))

    def test_a_missing_explicit_override_is_still_red_and_never_falls_back_to_main(self):
        with env(**{dsh_root.MAIN_ROOT_ENV: self.main,
                    "MMDM_TDA_DIR": os.path.join(self.base, "no-such-tda")}):
            with self.assertRaises(gt.RequiredAssetMissing):
                gt.require_miku(anchor=self.wt)
        with env(**{dsh_root.MAIN_ROOT_ENV: self.main,
                    "MMDM_VENDOR_DIR": os.path.join(self.base, "no-such-vendor")}):
            with self.assertRaises(vendor_refs.VendorRefBroken):
                vendor_refs.require("nanoem", anchor=self.wt)


class TheMainCheckoutStepIsLoadBearingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="t47-counterproof-")
        cls.main, cls.wt = build_tree(cls.base)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_without_the_main_checkout_candidate_every_locator_falls_back_to_the_anchor(self):
        with auto_env(self.main), mock.patch.object(
                dsh_root, "main_checkout",
                return_value=(None, "反证：主检出那一步被拿掉")):
            cands = dsh_root.candidates(("ground",), anchor=self.wt)
            self.assertTrue(all("main checkout" not in label for label, _path in cands), cands)
            self.assertEqual(ground_file(self.wt),
                             os.path.join(self.wt, ".dsh", "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(self.wt, ".dsh", "tda", "miku.pmx"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(self.wt, ".dsh", "vendor", "nanoem"))
            self.assertEqual(verify_qt.qt_root_auto(anchor=self.wt)[0],
                             os.path.join(self.wt, ".dsh", *QT_SUB))
            self.assertIn("the main-checkout candidate is unavailable", ground_message(self.wt))
            self.assertIn("the main-checkout candidate is unavailable", vendor_refs.vendor_site(self.wt).describe())
            self.assertIn("the main-checkout candidate is unavailable",
                          dsh_root.render(verify_qt.qt_candidates(anchor=self.wt))
                          + dsh_root.main_note(dsh_root.main_checkout(self.wt)[1]))
            self.assertNotEqual(ground_file(self.wt),
                                os.path.join(self.main, ".dsh", "ground", "sample.vmd"))


class TheGitStepIsRobustTest(unittest.TestCase):
    def setUp(self):
        self.anchor = tempfile.mkdtemp(prefix="t47-git-")
        self.addCleanup(shutil.rmtree, self.anchor, ignore_errors=True)

    def test_a_relative_git_common_dir_is_resolved_against_the_anchor(self):
        runner = fake_git("%s\n.git\n" % self.anchor)
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertEqual(main, self.anchor, why)
        self.assertIsNone(why)

    def test_an_absolute_git_common_dir_of_a_linked_worktree_gives_the_main_checkout(self):
        main = os.path.join(self.anchor, "main")
        os.makedirs(os.path.join(main, ".git"))
        runner = fake_git("%s\n%s\n" % (self.anchor, os.path.join(main, ".git").replace("\\", "/")))
        resolved, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertEqual(resolved, main, why)

    def test_not_a_git_repository_gives_no_candidate_and_a_reason(self):
        runner = fake_git("", rc=128, stderr="fatal: not a git repository (or any of the parent "
                                            "directories): .git")
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("rc=128", why)
        self.assertIn("not a git repository", why)

    def test_git_that_cannot_run_gives_no_candidate_and_a_reason(self):
        runner = fake_git(raises=OSError("git 不在 PATH 上"))
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("cannot run git", why)

    def test_an_anchor_that_is_not_the_top_of_its_git_tree_is_skipped(self):
        top = os.path.join(self.anchor, "repo")
        os.makedirs(os.path.join(top, "sub"))
        runner = fake_git("%s\n%s\n" % (top, os.path.join(top, ".git")))
        main, why = dsh_root.git_main_checkout(os.path.join(top, "sub"), runner=runner)
        self.assertIsNone(main)
        self.assertIn("the top", why)

    def test_a_common_dir_that_is_not_named_dot_git_is_not_guessed(self):
        runner = fake_git("%s\n%s\n" % (self.anchor,
                                        os.path.join(self.anchor, "super", ".git", "modules", "x")))
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("--git-common-dir", why)

    def test_unexpected_output_is_not_guessed(self):
        main, why = dsh_root.git_main_checkout(self.anchor, runner=fake_git("only one line\n"))
        self.assertIsNone(main)
        self.assertIn("two lines", why)

    def test_a_missing_main_candidate_leaves_the_candidate_list_and_a_note(self):
        with env(**{dsh_root.MAIN_ROOT_ENV: None}), mock.patch.object(
                dsh_root, "main_checkout", return_value=(None, "counter-evidence: no git")):
            cands = dsh_root.candidates(("vendor",), anchor=self.anchor)
            self.assertTrue(all("main checkout" not in label for label, _path in cands), cands)
            self.assertTrue(cands[0][0].startswith("<anchor>"), cands)
            self.assertIn("the main-checkout candidate is unavailable (counter-evidence: no git)",
                          dsh_root.main_note(dsh_root.main_checkout(self.anchor)[1]))
            self.assertNotIn("main checkout", dsh_root.render(cands))

    def test_every_candidate_is_an_absolute_path_and_exists_checked(self):
        with auto_env(self.anchor):
            cands = dsh_root.candidates(("tda", "miku.pmx"), anchor=self.anchor)
            for _label, path in cands:
                self.assertTrue(os.path.isabs(path), path)
            self.assertEqual(dsh_root.render(cands).count("(missing)"), len(cands))
            self.assertIsNone(dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor))
            write(os.path.join(self.anchor, ".dsh", "tda", "miku.pmx"), b"x\n")
            self.assertEqual(
                dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor,
                                  exists=os.path.isfile),
                os.path.join(self.anchor, ".dsh", "tda", "miku.pmx"))
            self.assertIsNone(
                dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor),
                "the default existence check is isdir => miku.pmx is a file, so it does not count as a hit")

    def test_the_ancestor_chain_length_is_unchanged(self):
        with auto_env(self.anchor):
            self.assertEqual(len(dsh_root.candidates(("ground",), anchor=self.anchor, lookups=0)),
                             2)
            self.assertEqual(len(dsh_root.candidates(("ground",), anchor=self.anchor)),
                             2 + dsh_root.ANCESTOR_LOOKUPS)
            self.assertEqual(dsh_root.ANCESTOR_LOOKUPS, 6)


class TheRealLayoutPutsTheMainCheckoutFirstTest(unittest.TestCase):
    def test_the_main_checkout_of_this_tree_resolves(self):
        main, why = dsh_root.main_checkout(ROOT)
        self.assertIsNotNone(main, "this tree must resolve a main checkout on this machine (%s)" % why)
        self.assertTrue(os.path.isdir(os.path.join(main, ".git")),
                        "the .git of the main checkout root must be a **directory** (it is a file in a worktree, a directory in the main checkout): %s"
                        % main)

    def test_the_first_automatic_candidate_is_that_main_checkout(self):
        main, why = dsh_root.main_checkout(ROOT)
        if main is None:                       # pragma: no cover
            self.fail("cannot get the main checkout: %s" % why)
        for name, parts in RESOURCES:
            label, path = first_automatic(dsh_root.candidates(parts, anchor=ROOT))
            self.assertEqual(path, os.path.join(main, ".dsh", *parts), name)
            self.assertIn("main checkout", label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
