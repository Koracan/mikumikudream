#!/usr/bin/env python3
"""必需但**不可提交**的资产的定位与红契约：`.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd`。

它们的再分发条件不允许入库，所以只能待在各机的 `.dsh/` 下；需要它们的用例走
`require_miku()` / `require_lamb()`（缺 ⇒ **红** + 取回入口 + 全部候选，**不许** skip）。
寻址顺序唯一的实现是 `tools/dsh_root.py`，这里只把结论翻译成红 / 不红。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import dsh_root  # noqa: E402

ANCESTOR_LOOKUPS = 6


def dsh_dir(anchor=REPO_ROOT):
    """`.dsh/` 本身（不是它下面的某一类资源）：寻址顺序的第一条自动候选所在的那棵树。"""
    anchor = os.path.abspath(anchor)
    main_root, _why = dsh_root.main_checkout(anchor)
    return os.path.join(main_root or anchor, ".dsh")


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
