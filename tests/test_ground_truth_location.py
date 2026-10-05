#!/usr/bin/env python3
import ast
import contextlib
import glob
import os
import re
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

import dsh_root  # noqa: E402
import ground_truth as gt  # noqa: E402

REQUIRED_TRUTH_FILES = (
    ("collect2", "ikon-nocam", "ikon-nocam.vmd"),
    ("collect2", "ikoff-nocam", "ikoff-nocam.vmd"),
)


PINNED_SITE_SUBPARTS = (".dsh", "ground")
PINNED_ANCESTOR_LOOKUPS = 6


class SiteGuardDisagreement(AssertionError):
    pass


def pinned_site_positions(anchor=None):
    anchor = os.path.abspath(gt.REPO_ROOT if anchor is None else anchor)
    positions = []
    main_root = dsh_root.main_checkout(anchor)[0]
    if main_root:
        positions.append(("the main checkout's .dsh/ground (first automatic candidate; the same position tests/test_02_dsh_root.py pins as ②)",
                          os.path.join(main_root, *PINNED_SITE_SUBPARTS)))
    positions.append(("<anchor>/.dsh/ground (anchor=%s)" % anchor,
                      os.path.join(anchor, *PINNED_SITE_SUBPARTS)))
    directory = anchor
    for _ in range(PINNED_ANCESTOR_LOOKUPS):
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
        positions.append(("the .dsh/ground under the ancestor %s" % directory,
                          os.path.join(directory, *PINNED_SITE_SUBPARTS)))
    positions.append(("the old layout dirname(dirname(anchor))/ground (depth hardcoded, kept only for compatibility)",
                      gt.legacy_ground_dir(anchor)))
    return positions


def _judge_the_missing_site(anchor, resolved):
    positions = pinned_site_positions(anchor)
    existing = [(label, path) for label, path in positions if os.path.isdir(path)]
    if not existing:
        return None
    paths = []
    for _label, path in existing:
        if path not in paths:
            paths.append(path)
    found = ", ".join(paths)
    table = dsh_root.render(positions, exists=os.path.isdir)
    raise SiteGuardDisagreement(
        "★ the criterion itself is broken ★ the ground-truth site is at %s but the locator cannot see it"
        " -- two independent verdicts disagree => **red**"
        " (this is neither a skip nor \"the environment is broken\").\n"
        "  - primary verdict (the one implementation, `gt.site()`): %s\n"
        "  - secondary verdict (the **literal** table of pinned positions; same source as the candidate"
        " positions pinned by tests/test_02_dsh_root.py): %s\n"
        "  - the whole table of pinned positions (%d entries, each marked present/absent): %s\n"
        "  meaning: the site really is at one of those pinned positions but the primary verdict reports"
        " \"no site\" => the locator (site()/candidates() in tests/ground_truth.py) or the candidate table"
        " it depends on (tools/dsh_root.py) has **regressed**.\n"
        "  how to fix: read the candidate table and the existence check in site()/candidates();"
        " ★ never turn this guard into \"skip when the primary verdict says there is none\" ★"
        " -- a guard that the regression of the thing under test can silently void is not a guard"
        " (a silent skip looks like a pass)."
        % (found, resolved.describe(), table, len(positions), table))


def site_marker(anchor=None):
    anchor = gt.REPO_ROOT if anchor is None else anchor
    override = os.environ.get(gt.GROUND_DIR_ENV)
    if override:
        return os.path.abspath(override)
    resolved = gt.site(anchor)
    if resolved.found:
        return resolved.root
    return _judge_the_missing_site(anchor, resolved)


@contextlib.contextmanager
def env(name, value):
    saved = os.environ.get(name)
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = saved


class GroundSiteResolutionTest(unittest.TestCase):
    def test_the_canonical_site_wins_over_the_legacy_depth_expression(self):
        resolved = gt.site(gt.REPO_ROOT)
        if not resolved.found:
            self.skipTest("the ground-truth site as a whole is not on this machine (a clean clone). " + resolved.describe())
        self.assertTrue(resolved.root.endswith(os.path.join(".dsh", "ground")),
                        "the site must resolve to some <X>/.dsh/ground: " + resolved.describe())
        repo_root = os.path.dirname(os.path.dirname(resolved.root))
        self.assertEqual(gt.site(repo_root).root, resolved.root, "the repository root has to hit the same site")
        self.assertNotEqual(gt.legacy_ground_dir(repo_root), resolved.root,
                            "the old spelling dirname(dirname(<repo>))/ground points at the **parent** of the repository")
        self.assertEqual(resolved.candidates[-1][1], gt.legacy_ground_dir(gt.REPO_ROOT),
                         "the old spelling may only be the last candidate (kept for the old layout)")

    def test_the_legacy_expression_alone_misses_a_repo_root_shaped_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            demo = os.path.join(tmp, ".dsh", "ground", "collect2")
            os.makedirs(demo)
            with open(os.path.join(demo, "cam-authored.vmd"), "wb") as handle:
                handle.write(b"not a real vmd, only a placeholder for the locator test")
            with env(gt.GROUND_DIR_ENV, None):
                found = gt.require("collect2", "cam-authored.vmd", anchor=tmp)
            self.assertTrue(os.path.isfile(found), found)
            legacy = gt.legacy_ground_dir(tmp)
            self.assertFalse(os.path.isdir(legacy),
                             "the old spelling resolves to the parent directory on this anchor (it is only green when that directory happens to exist here): %s" % legacy)
            self.assertNotEqual(os.path.dirname(os.path.dirname(found)), legacy)


class SkipVersusRedTest(unittest.TestCase):
    def test_explicit_ground_dir_that_does_not_exist_is_red(self):
        bogus = os.path.join(gt.REPO_ROOT, "build", "no-such-ground-site")
        with env(gt.GROUND_DIR_ENV, bogus):
            with self.assertRaises(gt.GroundTruthBroken) as caught:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd")
            text = str(caught.exception)
        self.assertIn(gt.GROUND_DIR_ENV, text)
        self.assertIn("candidates searched", text)

    def test_an_empty_ground_dir_is_red_not_a_silent_skip(self):
        with tempfile.TemporaryDirectory() as empty:
            with env(gt.GROUND_DIR_ENV, empty):
                for relative in (("collect2", "ikon-nocam", "ikon-nocam.vmd"),
                                 ("collect2", "ikoff-nocam", "ikoff-nocam.vmd")):
                    with self.assertRaises(gt.GroundTruthBroken) as caught:
                        gt.require(*relative)
                    self.assertIn("but the file this run needs is not", str(caught.exception))

    def test_pointing_at_the_real_site_is_green(self):
        resolved = gt.site(gt.REPO_ROOT)
        if not resolved.found:
            self.skipTest("the ground-truth site as a whole is not on this machine. " + resolved.describe())
        with env(gt.GROUND_DIR_ENV, resolved.root):
            self.assertTrue(os.path.isfile(gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd")))
            self.assertTrue(os.path.isfile(gt.require("collect2", "ikoff-nocam", "ikoff-nocam.vmd")))

    def test_a_missing_site_skips_and_prints_every_candidate(self):
        with tempfile.TemporaryDirectory() as lonely:
            with env(gt.GROUND_DIR_ENV, None):
                with self.assertRaises(gt.GroundTruthUnavailable) as caught:
                    gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", anchor=lonely)
                text = str(caught.exception)
        self.assertIn("candidates searched", text)
        for _label, path in gt.candidates(lonely):
            self.assertIn(path, text, "the skip reason is missing a candidate path: %s" % path)

    def test_an_explicit_file_override_that_is_missing_is_red(self):
        name = "MMDM_EXPLICIT_FILE_OVERRIDE"
        with env(name, os.path.join(gt.REPO_ROOT, "build", "no-such-model.pmx")):
            with self.assertRaises(gt.GroundTruthBroken) as caught:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", env=name)
            self.assertIn(name, str(caught.exception))


class RequiredTruthFilesTest(unittest.TestCase):
    def test_every_required_truth_file_exists_when_the_site_marker_is_present(self):
        marker = site_marker()
        if marker is None:
            self.skipTest("the ground-truth site as a whole is not on this machine (a clean clone? "
                          "the collection flow is in docs/mmd-oracle-refresh.md), and $%s is not set "
                          "either; this suite needs %d truth files. %s"
                          % (gt.GROUND_DIR_ENV, len(REQUIRED_TRUTH_FILES),
                             gt.site(gt.REPO_ROOT).describe()))
        problems = []
        for relative in REQUIRED_TRUTH_FILES:
            try:
                gt.require(*relative)
            except gt.GroundTruthUnavailable as exc:
                problems.append("the site marker holds (%s) but nothing resolves at all: %s" % (marker, exc))
            except gt.GroundTruthBroken as exc:
                problems.append(str(exc))
        self.assertEqual(problems, [], "the site marker holds (%s) but these truth files are not there "
                                       "(fill them in, or drop the case's dependency on them, or point "
                                       "$%s at where it belongs):\n  "
                                       % (marker, gt.GROUND_DIR_ENV) + "\n  ".join(problems))


class SiteMarkerJudgesTheSiteNotTheDshDirTest(unittest.TestCase):
    def test_a_dsh_dir_without_ground_is_not_a_site_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            anchor = os.path.join(tmp, "proj", ".dsh", "wt", "trap")
            os.makedirs(anchor)
            os.makedirs(os.path.join(tmp, "proj", ".dsh", "miku"))
            os.makedirs(os.path.join(tmp, "proj", ".dsh", "vendor"))
            self.assertTrue(os.path.isdir(os.path.join(tmp, "proj", ".dsh")),
                            "premise: this tree does have a .dsh/ (the clean-up only removes ground)")
            self.assertFalse(os.path.isdir(os.path.join(tmp, "proj", ".dsh", "ground")),
                             "premise: .dsh/ground is not there (that is the normal state after a clean-up)")
            with env(gt.GROUND_DIR_ENV, None):
                self.assertIsNone(site_marker(anchor),
                                  "`.dsh/` is there and `.dsh/ground` is not => the ground-truth site is not on this machine => the flag must not hold"
                                  "(otherwise the routine clean-up would make this guard go red)")

    def test_an_explicit_ground_dir_keeps_the_marker_present_even_when_it_is_empty(self):
        with tempfile.TemporaryDirectory() as empty:
            with env(gt.GROUND_DIR_ENV, empty):
                self.assertEqual(site_marker(), os.path.abspath(empty),
                                 "an explicit value is the broken-environment tier; the guard has to judge it (red), it must not degrade into a skip")


def _resolver_that_sees_nothing(anchor=gt.REPO_ROOT):
    anchor = os.path.abspath(anchor)
    return gt.GroundSite(None, gt.candidates(anchor),
                         main_why="counter-evidence ①: gt.site() was patched at a **single** point into \"finds nothing\"")


class TheTwoJudgementsMustAgreeTest(unittest.TestCase):
    def test_the_positive_control_the_two_judgements_agree_on_the_normal_layout(self):
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("the ground-truth site as a whole is not on this machine (a clean clone). " + resolved.describe())
            marker = site_marker()
            main_root = dsh_root.main_checkout(gt.REPO_ROOT)[0]
        literals = [os.path.join(gt.REPO_ROOT, *PINNED_SITE_SUBPARTS)]
        if main_root:
            literals.append(os.path.join(main_root, *PINNED_SITE_SUBPARTS))
        self.assertEqual(marker, resolved.root, "the normal layout: the flag = the site root the primary verdict (gt.site) resolves to")
        self.assertIn(marker, literals,
                      "the normal layout: the site must land on a **pinned position**, "
                      "② (main checkout) / ③ (anchor) => primary and secondary agree "
                      "(the secondary verdict's table has both of them, see the pinning case "
                      "below): %s" % literals)

    def test_counterproof_a_a_single_point_patch_of_the_resolver_turns_the_guard_red(self):
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("the ground-truth site as a whole is not on this machine (a clean clone) -- "
                              "there is no site at the pinned positions either, so this case has no "
                              "premise. " + resolved.describe())
            with mock.patch.object(gt, "site", _resolver_that_sees_nothing):
                with self.assertRaises(SiteGuardDisagreement) as caught:
                    site_marker()
        text = str(caught.exception)
        self.assertIn("the locator cannot see it", text, "when it goes red it has to name \"the site is at X but the locator cannot see it\": %s" % text)
        self.assertIn(resolved.root, text, "when it goes red it has to name where the site is: %s" % text)
        self.assertIn("gt.site()", text, "when it goes red it has to name that it was the primary verdict reporting \"none\": %s" % text)
        self.assertEqual(text.splitlines()[0].count(resolved.root), 1,
                         "that site may only be named once in the red text (the de-duplication rule): %s" % text.splitlines()[0])

    def test_counterproof_a_holds_on_a_built_tree_not_only_on_this_machine(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = os.path.join(tmp, ".dsh", "ground")
            os.makedirs(site)
            with open(os.path.join(site, "sample.vmd"), "wb") as handle:
                handle.write(b"placeholder for the pinned-position cross-check")
            with env(gt.GROUND_DIR_ENV, None), env(dsh_root.MAIN_ROOT_ENV, None), \
                    mock.patch.object(gt, "site", _resolver_that_sees_nothing):
                with self.assertRaises(SiteGuardDisagreement) as caught:
                    site_marker(tmp)
            text = str(caught.exception)
        self.assertIn("the locator cannot see it", text)
        self.assertIn(os.path.join(os.path.abspath(tmp), ".dsh", "ground"), text,
                      "when it goes red it has to name that pinned position: %s" % text)

    def test_counterproof_b_an_empty_pinned_table_does_not_change_the_normal_conclusion(self):
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("the ground-truth site as a whole is not on this machine (a clean clone). " + resolved.describe())
            expected = site_marker()
            self.assertEqual(expected, resolved.root)
            with mock.patch(__name__ + ".pinned_site_positions", return_value=[]):
                self.assertEqual(site_marker(), expected,
                                 "an empty table **must not** change the conclusion of the normal layout (red is only triggered by the two verdicts conflicting)")

    def test_the_pinned_table_is_the_same_positions_as_the_addressing_contract(self):
        anchor = gt.REPO_ROOT
        with env(gt.GROUND_DIR_ENV, None):
            positions = pinned_site_positions(anchor)
            primary = gt.candidates(anchor)
            main_root, why = dsh_root.main_checkout(anchor)
        self.assertIsNotNone(main_root, "this tree must resolve the main checkout (%s)" % why)
        self.assertEqual([path for _label, path in positions], [path for _label, path in primary],
                         "the secondary verdict's position table must be entry for entry the same "
                         "positions in the same order as the primary verdict's candidate table (same "
                         "source); **an empty table / a missing entry / a wrong order is itself a "
                         "defect** (once the secondary verdict is silently switched off or looks at the "
                         "wrong position, nobody cross-checks when the primary verdict breaks):\n"
                         "  table           = %s\n  candidate table = %s" % (positions, primary))
        self.assertEqual(positions[0][1], os.path.join(main_root, ".dsh", "ground"),
                         "② the main checkout must be the **first** position (ticket 47; that is exactly what test_02_dsh_root.py pins): %s" % positions)
        self.assertEqual(positions[1][1], os.path.join(anchor, ".dsh", "ground"),
                         "③ the anchor must come **immediately** after ②: %s" % positions)
        self.assertEqual(positions[-1][1], gt.legacy_ground_dir(anchor),
                         "⑤ the old layout (depth hardcoded, kept only for compatibility) must be the **last** position: %s" % positions)
        for _label, path in positions[2:-1]:
            parent = os.path.dirname(os.path.dirname(path))
            self.assertTrue(os.path.abspath(anchor).startswith(os.path.join(parent, "")),
                            "④ this entry of the ancestor chain is not above the anchor: %s (whole table = %s)" % (path, positions))
        if os.path.abspath(anchor) == os.path.abspath(main_root):
            self.assertEqual(positions[0][1], positions[1][1],
                             "the anchor is the main checkout => ② and ③ name the same path, but both **have to be there** (the table is not de-duplicated): %s" % positions)
        else:
            self.assertNotEqual(positions[0][1], positions[1][1],
                                "the anchor is not the main checkout => 2 and 3 have to be **two different** positions: %s" % positions)
        self.assertEqual(PINNED_ANCESTOR_LOOKUPS, dsh_root.ANCESTOR_LOOKUPS,
                         "the ancestor depth is hardcoded here = = the same value as the dsh_root contract; if that side changes this has to go **red**, "
                         "not let the secondary verdict quietly drift along")


def _is_dirname_call(node):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "dirname")


def _is_dirname_of_dirname(node):
    return _is_dirname_call(node) and len(node.args) == 1 and _is_dirname_call(node.args[0])


def _ground_words(node):
    return {argument.value for argument in node.args
            if isinstance(argument, ast.Constant) and argument.value in ("ground", ".dsh")}


def _is_absolute_path_literal(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and bool(re.match(r"^([A-Za-z]:[\\/]|//)", node.value)))


class NoHandRolledGroundLocatorTest(unittest.TestCase):
    def test_no_test_module_hand_rolls_the_ground_site_path(self):
        offenders = []
        for path in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
            with open(path, "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "join"):
                    continue
                for argument in node.args:
                    if _is_dirname_of_dirname(argument) and _ground_words(node):
                        offenders.append("%s:%d locates the ground truth with the depth-hardcoded dirname(dirname(...))"
                                         % (os.path.basename(path), node.lineno))
                        break
                    if _is_absolute_path_literal(argument):
                        offenders.append("%s:%d builds the path out of a machine-local absolute path %r (locate through ground_truth)"
                                         % (os.path.basename(path), node.lineno, argument.value))
                        break
        self.assertEqual(offenders, [],
                         "locating the ground-truth site or a machine-local path is only allowed in tests/ground_truth.py:\n  "
                         + "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main(verbosity=2)
