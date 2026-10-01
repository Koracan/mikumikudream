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
        head = ("真值现场 = %s" % self.root) if self.found else "真值现场**没找到**"
        if self.override is not None and not self.found:
            head = ("$%s=%s 不是一个目录" % (GROUND_DIR_ENV, self.override))
        return (head + "；找过的候选（按查找顺序）：" + dsh_root.render(self.candidates)
                + dsh_root.main_note(self.main_why))


def legacy_ground_dir(anchor=REPO_ROOT):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(anchor))), "ground")


def candidates(anchor=REPO_ROOT, main=None):
    found = dsh_root.candidates(("ground",), anchor=anchor, lookups=ANCESTOR_LOOKUPS, main=main)
    found.append(("旧布局 dirname(dirname(anchor))/ground（写死深度，仅兼容）",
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
        raise TypeError("require() 不认识这些参数：%s" % ", ".join(sorted(kwargs)))
    if env:
        declared = os.environ.get(env)
        if declared:
            declared = os.path.abspath(declared)
            if not os.path.isfile(declared):
                raise GroundTruthBroken(
                    "$%s=%s 显式指向的这个文件不存在或不是一个文件（显式指定却不在 = 环境坏了，"
                    "不是「没有真值」）。真值现场：%s" % (env, declared, site(anchor).describe()))
            return declared
    resolved = site(anchor)
    relative = os.path.join(*relparts) if relparts else ""
    if resolved.override is not None and not resolved.found:
        raise GroundTruthBroken(
            "$%s=%s 不是一个目录（显式指定却不在 = 环境坏了，不是「没有真值」）。要的文件是 ground/%s。%s"
            % (GROUND_DIR_ENV, resolved.override, relative, resolved.describe()))
    if not resolved.found:
        reason = ("真值现场不在本机（干净克隆？采集流程见 docs/mmd-oracle-refresh.md）："
                  "要的文件是 ground/%s。%s" % (relative, resolved.describe()))
        raise GroundTruthUnavailable(reason)
    path = os.path.join(resolved.root, *relparts)
    if not os.path.isfile(path):
        raise GroundTruthBroken(
            "真值现场在（%s），但这次要用的文件不在：%s。%s —— 现场在而具体文件缺是**环境坏了**"
            "（曾经这种情形是静默 skip，于是「看起来绿」）；补齐这份文件，或把 $%s 指到别处的现场。"
            % (resolved.root, path, resolved.describe(), GROUND_DIR_ENV))
    return path


def expected_path(*relparts, **kwargs):
    anchor = kwargs.pop("anchor", REPO_ROOT)
    if kwargs:
        raise TypeError("expected_path() 不认识这些参数：%s" % ", ".join(sorted(kwargs)))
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
    parser = argparse.ArgumentParser(description="打印真值现场的定位结论与全部候选")
    parser.add_argument("--anchor", default=REPO_ROOT, help="从哪棵树开始找（默认本测试树的仓库根）")
    parser.add_argument("--require", action="append", default=[],
                        help="要一个文件（相对现场根，例如 collect2/cam-authored.vmd）；可重复")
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
        return ("$%s（显式指定文件）" % TDA_MIKU_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(TDA_DIR_ENV)
    if declared_dir:
        return ("$%s（显式指定目录）" % TDA_DIR_ENV,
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
        "  为什么它不在仓库里：模型条款 Prohibitions #1「不得再分发未处理的原始模型」"
        "（Redistributing the unprocessed original model is forbidden）—— 法律原因，"
        "所以它只能本机放一份（.dsh/ 已被 .gitignore 覆盖，git check-ignore 认得它）。\n"
        "  怎么补：去 %s 下载，解压到 <repo>/.dsh/tda/ 下，最终路径 = <repo>/.dsh/tda/miku.pmx"
        "（也可用 $%s 指文件、$%s 指目录显式覆盖）。\n"
        "  为什么不像别的资产那样 skip：需要完整人物模型的测试**只有这一份**用例；"
        "静默跳过会让这一整类覆盖变成 0，而 [SKIP-CENSUS] 看起来只是「少跑了一条」。"
        % (MIKU_DOWNLOAD_URL, TDA_MIKU_ENV, TDA_DIR_ENV))


def require_miku(anchor=REPO_ROOT):
    override = miku_override()
    if override:
        label, path = override
        if not os.path.isfile(path):
            raise RequiredAssetMissing(
                "%s=%s 显式指向的这个文件不存在（显式指定却不在 = 环境坏了，不是「没有模型」；"
                "而且显式指定**不回落到猜测**）。\n"
                "  找过的候选（按查找顺序）：%s\n%s"
                % (label, path, _describe_miku_candidates(anchor), _miku_missing_details()))
        return path
    path = miku_path(anchor)
    if path:
        return path
    raise RequiredAssetMissing(
        "需要完整人物模型的测试用的那份模型不在本机（**这一条故意不 skip**）。\n"
        "  要的文件：%s\n"
        "  找过的候选（按查找顺序）：%s\n%s"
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
        return ("$%s（显式指定文件）" % LAMB_FILE_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(LAMB_DIR_ENV)
    if declared_dir:
        return ("$%s（显式指定目录）" % LAMB_DIR_ENV,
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
        "  为什么它不在仓库里：它是**第三方动作**（分发条件**不允许再配布**）——"
        "所以它只能本机放一份（.dsh/ 已被 .gitignore 覆盖，git check-ignore 认得它）。\n"
        "  怎么补：去 %s 下载（★ **密码在视频简介**里：%s ★），最终路径 = <repo>/.dsh/lamb/lamb-long.vmd"
        "（也可用 $%s 指文件、$%s 指目录显式覆盖）。下载包里那一份若叫 %s，它与标准件**逐字节相同**"
        "（本机实测同一个 sha256），改名或复制过来即可。\n"
        "  为什么不像别的资产那样 skip：标准动作**只有这一份**用例（用户 2026-09-29 的决定：lamb 是标准动作的"
        "样板）；静默跳过会让「动作读得进来、驱动得上、折叠得对」这一整类覆盖变成 0，"
        "而 [SKIP-CENSUS] 看起来只是「少跑了一条」。"
        % (LAMB_DOWNLOAD_URL, LAMB_PASSWORD_URL, LAMB_FILE_ENV, LAMB_DIR_ENV, LAMB_ALT_NAME))


def require_lamb(anchor=REPO_ROOT):
    override = lamb_override()
    if override:
        label, path = override
        if not os.path.isfile(path):
            raise RequiredAssetMissing(
                "%s=%s 显式指向的这个文件不存在（显式指定却不在 = 环境坏了，不是「没有标准动作」；"
                "而且显式指定**不回落到猜测**）。\n"
                "  找过的候选（按查找顺序）：%s\n%s"
                % (label, path, _describe_lamb_candidates(anchor), _lamb_missing_details()))
        return path
    path = lamb_path(anchor)
    if path:
        return path
    raise RequiredAssetMissing(
        "需要标准动作的测试用的那份动作不在本机（**这一条故意不 skip**）。\n"
        "  要的文件：%s\n"
        "  找过的候选（按查找顺序）：%s\n%s"
        % (lamb_candidates(anchor)[0][1], _describe_lamb_candidates(anchor), _lamb_missing_details()))
