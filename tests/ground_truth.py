#!/usr/bin/env python3
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

_TOOLS = os.path.join(REPO_ROOT, "tools")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from tools.assets import external_assets  # noqa: E402
from tools.common import local_root  # noqa: E402


MIKU_DOWNLOAD_URL = external_assets.MODEL.url
TDA_DIR_ENV = "MMDM_TDA_DIR"
TDA_MIKU_ENV = "MMDM_TDA_MIKU"
TDA_MIKU_RELPARTS = (external_assets.MODEL.sub, external_assets.MODEL.final_name)

#: 这一次是不是 CI 跑：两份不许入库的资产在 CI 上按 skip 计，显式覆盖仍然照用。
CI_ENV = "MMDM_CI"
CI_FALSE = ("", "0", "false", "no")


def ci_run():
    return (os.environ.get(CI_ENV) or "").strip().lower() not in CI_FALSE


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


def miku_site(anchor=REPO_ROOT):
    return local_root.site(TDA_MIKU_RELPARTS, repo=anchor, override=miku_override(),
                           exists=os.path.isfile)


def miku_candidates(anchor=REPO_ROOT):
    return miku_site(anchor).candidates


def _describe_miku_candidates(anchor=REPO_ROOT):
    return local_root.render(miku_candidates(anchor), exists=os.path.isfile)


def miku_path(anchor=REPO_ROOT):
    return miku_site(anchor).root


def _miku_ci_skip(anchor):
    return (
        "%s is set: this run is a CI run, and the model the tests needing the full character model use may not"
        " be redistributed (model clause Prohibitions #1), so it is not part of a CI checkout.\n"
        "  candidates searched (in lookup order): %s\n"
        "  how to run it anyway: point $%s at the file or $%s at its directory -- an explicit override is"
        " honoured even when $%s is set (the local path is %s)."
        % (CI_ENV, _describe_miku_candidates(anchor), TDA_MIKU_ENV, TDA_DIR_ENV, CI_ENV,
           os.path.join(".local", *TDA_MIKU_RELPARTS)))


def _miku_missing_details():
    return (
        "  why it is not in the repository: model clause Prohibitions #1, Redistributing the unprocessed original model is forbidden"
        " -- a legal reason, "
        "so it can only live on one machine (.local/ is already covered by .gitignore, git check-ignore knows it).\n"
        "  how to complete it: download from %s, unpack under <repo>/.local/tda/, the final path = <repo>/.local/tda/miku.pmx"
        "($%s can point at the file and $%s at the directory to override it explicitly).\n"
        "  why it does not skip like the other assets: the tests that need the full character model have **only this one** case; "
        "a silent skip would turn that whole class of coverage into 0, while [SKIP-CENSUS] would look like one case fewer."
        % (MIKU_DOWNLOAD_URL, TDA_MIKU_ENV, TDA_DIR_ENV))


def require_miku(anchor=REPO_ROOT):
    override = miku_override()
    if ci_run() and not override:
        raise unittest.SkipTest(_miku_ci_skip(anchor))
    site = miku_site(anchor)
    if site.root:
        return site.root
    if override:
        label, path = override
        raise RequiredAssetMissing(
            "%s=%s points explicitly at a file that does not exist (explicitly given but not there = a broken environment, not no model; "
            "and an explicit override **does not fall back to a guess**).\n"
            "  candidates searched (in lookup order): %s\n%s"
            % (label, path, _describe_miku_candidates(anchor), _miku_missing_details()))
    raise RequiredAssetMissing(
        "the model the tests needing the full character model use is not on this machine (**this one deliberately does not skip**).\n"
        "  the file wanted: %s\n"
        "  candidates searched (in lookup order): %s\n%s"
        % (miku_candidates(anchor)[0][1], _describe_miku_candidates(anchor), _miku_missing_details()))


LAMB_DOWNLOAD_URL = external_assets.MOTION.url
LAMB_PASSWORD_URL = external_assets.MOTION.password_url
LAMB_DIR_ENV = "MMDM_LAMB_DIR"
LAMB_FILE_ENV = "MMDM_LAMB_FILE"
LAMB_RELPARTS = (external_assets.MOTION.sub, external_assets.MOTION.final_name)
LAMB_ALT_NAME = external_assets.MOTION.member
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


def lamb_site(anchor=REPO_ROOT):
    return local_root.site(LAMB_RELPARTS, repo=anchor, override=lamb_override(),
                           exists=os.path.isfile)


def lamb_candidates(anchor=REPO_ROOT):
    return lamb_site(anchor).candidates


def _describe_lamb_candidates(anchor=REPO_ROOT):
    return local_root.render(lamb_candidates(anchor), exists=os.path.isfile)


def lamb_path(anchor=REPO_ROOT):
    return lamb_site(anchor).root


def _lamb_ci_skip(anchor):
    return (
        "%s is set: this run is a CI run, and the standard motion is a third-party motion whose distribution"
        " terms do not allow redistribution, so it is not part of a CI checkout.\n"
        "  candidates searched (in lookup order): %s\n"
        "  how to run it anyway: point $%s at the file or $%s at its directory -- an explicit override is"
        " honoured even when $%s is set (the local path is %s)."
        % (CI_ENV, _describe_lamb_candidates(anchor), LAMB_FILE_ENV, LAMB_DIR_ENV, CI_ENV,
           os.path.join(".local", *LAMB_RELPARTS)))


def _lamb_missing_details():
    return (
        "  why it is not in the repository: it is a **third-party motion** (the redistribution terms **do not allow redistribution**) -- "
        "so it can only live on one machine (.local/ is already covered by .gitignore, git check-ignore knows it).\n"
        "  how to complete it: download from %s (the **password is in the video description**: %s), the final path = <repo>/.local/lamb/lamb-long.vmd"
        "($%s can point at the file and $%s at the directory to override it explicitly). If the copy inside the download is called %s, it is **byte-for-byte identical**"
        "to the standard one (measured to have the same sha256 on this machine), so renaming or copying it over is enough.\n"
        "  why it does not skip like the other assets: the standard motion has **only this one** case (the user decision of 2026-09-29: lamb is the standard"
        " model); a silent skip would turn the whole class of coverage -- motion reads in, drives, folds correctly -- into 0, "
        "while [SKIP-CENSUS] would look like one case fewer."
        % (LAMB_DOWNLOAD_URL, LAMB_PASSWORD_URL, LAMB_FILE_ENV, LAMB_DIR_ENV, LAMB_ALT_NAME))


def require_lamb(anchor=REPO_ROOT):
    override = lamb_override()
    if ci_run() and not override:
        raise unittest.SkipTest(_lamb_ci_skip(anchor))
    site = lamb_site(anchor)
    if site.root:
        return site.root
    if override:
        label, path = override
        raise RequiredAssetMissing(
            "%s=%s points explicitly at a file that does not exist (explicitly given but not there = a broken environment, not no standard motion; "
            "and an explicit override **does not fall back to a guess**).\n"
            "  candidates searched (in lookup order): %s\n%s"
            % (label, path, _describe_lamb_candidates(anchor), _lamb_missing_details()))
    raise RequiredAssetMissing(
        "the motion the tests needing the standard motion use is not on this machine (**this one deliberately does not skip**).\n"
        "  the file wanted: %s\n"
        "  candidates searched (in lookup order): %s\n%s"
        % (lamb_candidates(anchor)[0][1], _describe_lamb_candidates(anchor), _lamb_missing_details()))
