#!/usr/bin/env python3
import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import dsh_root  # noqa: E402

GROUND_DIR_ENV = "MMDM_GROUND_DIR"
ANCESTOR_LOOKUPS = 6


class GroundTruthUnavailable(unittest.SkipTest):
    pass


class GroundTruthBroken(AssertionError):
    pass


class GroundSite(object):
    __slots__ = ("root", "candidates", "override", "main_why")

    def __init__(self, root, candidates, override=None, main_why=None):
        self.root = root
        self.candidates = list(candidates)
        self.override = override
        self.main_why = main_why

    @property
    def found(self):
        return self.root is not None

    def describe(self):
        head = ("ground-truth site = %s" % self.root) if self.found else "ground-truth site **not found**"
        if self.override is not None and not self.found:
            head = ("$%s=%s is not a directory" % (GROUND_DIR_ENV, self.override))
        return (head + "; candidates searched (in lookup order): " + dsh_root.render(self.candidates)
                + dsh_root.main_note(self.main_why))


def legacy_ground_dir(anchor=REPO_ROOT):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(anchor))), "ground")


def candidates(anchor=REPO_ROOT, main=None):
    found = dsh_root.candidates(("ground",), anchor=anchor, lookups=ANCESTOR_LOOKUPS, main=main)
    found.append(("the old layout dirname(dirname(anchor))/ground (depth hardcoded, kept only for compatibility)",
                  legacy_ground_dir(anchor)))
    return found


def site(anchor=REPO_ROOT):
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    all_candidates = candidates(anchor, main)
    override = os.environ.get(GROUND_DIR_ENV)
    if override:
        root = os.path.abspath(override)
        return GroundSite(root if os.path.isdir(root) else None, all_candidates, override=root,
                          main_why=main[1])
    for _label, path in all_candidates:
        if os.path.isdir(path):
            return GroundSite(path, all_candidates, main_why=main[1])
    return GroundSite(None, all_candidates, main_why=main[1])


def require(*relparts, **kwargs):
    anchor = kwargs.pop("anchor", REPO_ROOT)
    env = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("require() does not know these arguments: %s" % ", ".join(sorted(kwargs)))
    if env:
        declared = os.environ.get(env)
        if declared:
            declared = os.path.abspath(declared)
            if not os.path.isfile(declared):
                raise GroundTruthBroken(
                    "$%s=%s points explicitly at a file that does not exist or is not a file (explicitly given but not there = a broken environment, "
                    "not there is no ground truth). ground-truth site: %s" % (env, declared, site(anchor).describe()))
            return declared
    resolved = site(anchor)
    relative = os.path.join(*relparts) if relparts else ""
    if resolved.override is not None and not resolved.found:
        raise GroundTruthBroken(
            "$%s=%s is not a directory (explicitly given but not there = a broken environment, not no ground truth). The file wanted is ground/%s. %s"
            % (GROUND_DIR_ENV, resolved.override, relative, resolved.describe()))
    if not resolved.found:
        reason = ("the ground-truth site is not on this machine (a clean clone? the capture procedure is in docs/mmd-oracle-refresh.md): "
                  "the file wanted is ground/%s. %s" % (relative, resolved.describe()))
        raise GroundTruthUnavailable(reason)
    path = os.path.join(resolved.root, *relparts)
    if not os.path.isfile(path):
        raise GroundTruthBroken(
            "the ground-truth site is there (%s), but the file this run needs is not: %s. %s -- a site that is there while a specific file is missing is a **broken environment**"
            "(this used to be a silent skip, so it looked green); complete that file, or point $%s at a site elsewhere."
            % (resolved.root, path, resolved.describe(), GROUND_DIR_ENV))
    return path


def expected_path(*relparts, **kwargs):
    anchor = kwargs.pop("anchor", REPO_ROOT)
    if kwargs:
        raise TypeError("expected_path() does not know these arguments: %s" % ", ".join(sorted(kwargs)))
    resolved = site(anchor)
    root = resolved.root
    if root is None:
        root = resolved.override or _expected_root(anchor)
    return os.path.join(root, *relparts)


def _expected_root(anchor=REPO_ROOT):
    return dsh_root.candidates(("ground",), anchor=anchor, lookups=ANCESTOR_LOOKUPS)[0][1]


def dsh_dir(anchor=REPO_ROOT):
    resolved = site(anchor)
    if resolved.root:
        return os.path.dirname(resolved.root)
    return os.path.dirname(_expected_root(anchor))


def available(anchor=REPO_ROOT):
    return site(anchor).found


def main(argv=None):
    parser = argparse.ArgumentParser(description="prints the ground-truth site location verdict and every candidate")
    parser.add_argument("--anchor", default=REPO_ROOT, help="which tree to start the search from (default: the repository root of this test tree)")
    parser.add_argument("--require", action="append", default=[],
                        help="want a file (relative to the site root, for example collect2/cam-authored.vmd); repeatable")
    args = parser.parse_args(argv)
    resolved = site(args.anchor)
    print("[INFO] anchor = %s" % os.path.abspath(args.anchor))
    print("[INFO] %s" % resolved.describe())
    rc = 0
    for relative in args.require:
        try:
            print("[OK] %s" % require(*relative.replace("\\", "/").split("/"), anchor=args.anchor))
        except unittest.SkipTest as exc:
            print("[SKIP] %s" % exc)
            rc = 3
        except AssertionError as exc:
            print("[FAIL] %s" % exc)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())


MIKU_DOWNLOAD_URL = "https://bowlroll.net/file/4576"
TDA_DIR_ENV = "MMDM_TDA_DIR"
TDA_MIKU_ENV = "MMDM_TDA_MIKU"
TDA_MIKU_RELPARTS = ("tda", "miku.pmx")


class RequiredAssetMissing(AssertionError):
    pass


def miku_override():
    declared_file = os.environ.get(TDA_MIKU_ENV)
    if declared_file:
        return ("$%s (explicitly given file)" % TDA_MIKU_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(TDA_DIR_ENV)
    if declared_dir:
        return ("$%s (explicitly given directory)" % TDA_DIR_ENV,
                os.path.join(os.path.abspath(declared_dir), TDA_MIKU_RELPARTS[-1]))
    return None


def miku_candidates(anchor=REPO_ROOT, main=None):
    return dsh_root.candidates(TDA_MIKU_RELPARTS, anchor=anchor, override=miku_override(),
                               lookups=ANCESTOR_LOOKUPS, main=main)


def _describe_miku_candidates(anchor=REPO_ROOT):
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    return (dsh_root.render(miku_candidates(anchor, main), exists=os.path.isfile)
            + dsh_root.main_note(main[1]))


def miku_path(anchor=REPO_ROOT):
    override = miku_override()
    if override:
        return override[1] if os.path.isfile(override[1]) else None
    for _label, path in miku_candidates(anchor):
        if os.path.isfile(path):
            return path
    return None


def _miku_missing_details():
    return (
        "  why it is not in the repository: model clause Prohibitions #1, Redistributing the unprocessed original model is forbidden"
        " -- a legal reason, "
        "so it can only live on one machine (.dsh/ is already covered by .gitignore, git check-ignore knows it).\n"
        "  how to complete it: download from %s, unpack under <repo>/.dsh/tda/, the final path = <repo>/.dsh/tda/miku.pmx"
        "($%s can point at the file and $%s at the directory to override it explicitly).\n"
        "  why it does not skip like the other assets: the tests that need the full character model have **only this one** case; "
        "a silent skip would turn that whole class of coverage into 0, while [SKIP-CENSUS] would look like one case fewer."
        % (MIKU_DOWNLOAD_URL, TDA_MIKU_ENV, TDA_DIR_ENV))


def require_miku(anchor=REPO_ROOT):
    override = miku_override()
    if override:
        label, path = override
        if not os.path.isfile(path):
            raise RequiredAssetMissing(
                "%s=%s points explicitly at a file that does not exist (explicitly given but not there = a broken environment, not no model; "
                "and an explicit override **does not fall back to a guess**).\n"
                "  candidates searched (in lookup order): %s\n%s"
                % (label, path, _describe_miku_candidates(anchor), _miku_missing_details()))
        return path
    path = miku_path(anchor)
    if path:
        return path
    raise RequiredAssetMissing(
        "the model the tests needing the full character model use is not on this machine (**this one deliberately does not skip**).\n"
        "  the file wanted: %s\n"
        "  candidates searched (in lookup order): %s\n%s"
        % (miku_candidates(anchor)[0][1], _describe_miku_candidates(anchor), _miku_missing_details()))


LAMB_DOWNLOAD_URL = "https://bowlroll.net/file/30717"
LAMB_PASSWORD_URL = "https://www.nicovideo.jp/watch/sm22498017"
LAMB_DIR_ENV = "MMDM_LAMB_DIR"
LAMB_FILE_ENV = "MMDM_LAMB_FILE"
LAMB_RELPARTS = ("lamb", "lamb-long.vmd")
LAMB_ALT_NAME = "lamb足ボーン長い人用.vmd"
LAMB_SHORT_VARIANT_NAME = "lamb足ボーン短い人用.vmd"


def lamb_override():
    declared_file = os.environ.get(LAMB_FILE_ENV)
    if declared_file:
        return ("$%s (explicitly given file)" % LAMB_FILE_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(LAMB_DIR_ENV)
    if declared_dir:
        return ("$%s (explicitly given directory)" % LAMB_DIR_ENV,
                os.path.join(os.path.abspath(declared_dir), LAMB_RELPARTS[-1]))
    return None


def lamb_candidates(anchor=REPO_ROOT, main=None):
    return dsh_root.candidates(LAMB_RELPARTS, anchor=anchor, override=lamb_override(),
                               lookups=ANCESTOR_LOOKUPS, main=main)


def _describe_lamb_candidates(anchor=REPO_ROOT):
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    return (dsh_root.render(lamb_candidates(anchor, main), exists=os.path.isfile)
            + dsh_root.main_note(main[1]))


def lamb_path(anchor=REPO_ROOT):
    override = lamb_override()
    if override:
        return override[1] if os.path.isfile(override[1]) else None
    for _label, path in lamb_candidates(anchor):
        if os.path.isfile(path):
            return path
    return None


def _lamb_missing_details():
    return (
        "  why it is not in the repository: it is a **third-party motion** (the redistribution terms **do not allow redistribution**) -- "
        "so it can only live on one machine (.dsh/ is already covered by .gitignore, git check-ignore knows it).\n"
        "  how to complete it: download from %s (the **password is in the video description**: %s), the final path = <repo>/.dsh/lamb/lamb-long.vmd"
        "($%s can point at the file and $%s at the directory to override it explicitly). If the copy inside the download is called %s, it is **byte-for-byte identical**"
        "to the standard one (measured to have the same sha256 on this machine), so renaming or copying it over is enough.\n"
        "  why it does not skip like the other assets: the standard motion has **only this one** case (the user decision of 2026-09-29: lamb is the standard"
        " model); a silent skip would turn the whole class of coverage -- motion reads in, drives, folds correctly -- into 0, "
        "while [SKIP-CENSUS] would look like one case fewer."
        % (LAMB_DOWNLOAD_URL, LAMB_PASSWORD_URL, LAMB_FILE_ENV, LAMB_DIR_ENV, LAMB_ALT_NAME))


def require_lamb(anchor=REPO_ROOT):
    override = lamb_override()
    if override:
        label, path = override
        if not os.path.isfile(path):
            raise RequiredAssetMissing(
                "%s=%s points explicitly at a file that does not exist (explicitly given but not there = a broken environment, not no standard motion; "
                "and an explicit override **does not fall back to a guess**).\n"
                "  candidates searched (in lookup order): %s\n%s"
                % (label, path, _describe_lamb_candidates(anchor), _lamb_missing_details()))
        return path
    path = lamb_path(anchor)
    if path:
        return path
    raise RequiredAssetMissing(
        "the motion the tests needing the standard motion use is not on this machine (**this one deliberately does not skip**).\n"
        "  the file wanted: %s\n"
        "  candidates searched (in lookup order): %s\n%s"
        % (lamb_candidates(anchor)[0][1], _describe_lamb_candidates(anchor), _lamb_missing_details()))
