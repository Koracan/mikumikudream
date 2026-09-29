#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真值现场（`.dsh/ground/`）定位的**唯一**入口 —— tests/ 下所有模块都从这里拿路径（候选表与顺序由 `tools/dsh_root.py`（`.dsh/` 寻址的唯一实现）给出）。

## 这是什么

「真值现场」是**真实 MikuMikuDance v9.32** 采下来的数据（骨骼/顶点流、真实 MMD 写出的 VMD 等）。
它**不进版本库**（第三方模型资产受 EULA 限制，见 ADR-0005；采集流程见 docs/mmd-oracle-refresh.md），
躺在仓库根的 `.dsh/ground/` 下。

## 为什么要有这个文件（三件事，都是踩过的坑）

1. **写死工作树深度 = 永远 skip**。`tests/test_24_camera_interp_byte_order.py:62` 与
   `tests/test_io_vmd_curve_semantics.py:34` 曾写成
   `os.path.join(os.path.dirname(os.path.dirname(ROOT)), "ground", ...)`：它只有在本测试树嵌在
   `<repo>/.dsh/wt/<name>` 时才**碰巧**指对（两次 dirname 正好回到 `<repo>/.dsh`）；在仓库根上跑
   （ROOT = `<repo>`）它解析到 `D:/Koracan/source/ground`（= 仓库的**父目录**），于是那些用例
   **永远 skip** —— 而 skip 看起来像通过。实测：master 基线 `Ran 484 tests ... skipped=10`，
   其中 5 条（test_24 的 3 条 + test_io_vmd 的 2 条，共 13 个用例）就是这一处。
2. **同一件事曾有 8 份实现**（每份各写一遍「往上找父目录」），改一处就有一处漏网：
   `tests/test_05_physics.py:32`、`tests/test_06_bake.py:48`、`tests/test_07_abc.py:38`、
   `tests/test_07_export_abc.py:43`、`tests/test_08_h1.py:439`、
   `tests/test_c3_append_translate.py:149`、`tests/test_fixture_channel_discipline.py:96`，
   以及上面第 1 条那两处。**全部已删**，只剩本文件一份。
3. **skip 与红必须分得清**：真值现场**整体不在本机**（干净克隆）是合法状态 ⇒ skip，但必须打印
   「找过的所有候选路径」；而**显式指定了却不在**、或**现场在而这次要用的具体文件不在** ⇒
   环境坏了，必须**红**。曾经这两条都退化成静默 skip，于是「看起来绿」。

## 定位规则（顺序即优先级 —— **唯一实现**：`tools/dsh_root.py`）

本文件**不自己拼候选**：候选表与顺序由 `tools/dsh_root.py`（`.dsh/` 寻址的**唯一**实现）给出，本文件只负责“缺了是红还是 skip”。

  ① `$MMDM_GROUND_DIR`（显式覆盖，**目录**；指定了就是权威，**不回落**到自动候选）；
  ② ★ `<主检出>/.dsh/ground`（= `<git-common-dir>/..` + `/.dsh/ground`，**第一自动候选**）★；
  ③ `<anchor>/.dsh/ground`（anchor 默认 = 本测试树的仓库根）；
  ④ 从 anchor 往上逐级找 `<p>/.dsh/ground`（最多 ANCESTOR_LOOKUPS 级）；
  ⑤ 历史上的写死深度写法 `dirname(dirname(anchor))/ground`（兼容旧布局，**排在最后**）。

★ **为什么主检出的排在 anchor 前面** ★：工作树可能在**仓库外**
（`git worktree add --detach ../verify-t05`、`git worktree add .dsh/t05b-verify`），那时 anchor 与祖先链都碰不到主检出
⇒ “寻址不到”会伪装成“资源没有”；而第三方资源全机**只有主检出那一份**。

## 三条纪律（**会失败的路径**见 tests/test_ground_truth_location.py）

  | 情形 | 行为 |
  |---|---|
  | `$MMDM_GROUND_DIR` 设了但**不是一个目录** | `GroundTruthBroken`（AssertionError）⇒ **红** |
  | 现场解析到了，但这次要用的**具体文件**不在 | `GroundTruthBroken`（AssertionError）⇒ **红** |
  | 现场**整体**找不到（干净克隆 / 没采过） | `GroundTruthUnavailable`（SkipTest）⇒ skip，理由里带**全部候选** |
  | `env="MMDM_EXPLICIT_FILE_OVERRIDE"` 这类显式**文件**覆盖设了却不存在 | `GroundTruthBroken` ⇒ **红** |

「显式指定」永远优先于任何猜测：显式指定却不在 = 环境坏了，**不是**「没有真值」。

跑法（自证工具，直接把候选与结论打出来）：

    <python> tests/ground_truth.py [--anchor <目录>] [--require <相对路径> ...]
"""
import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# anchor 默认 = 本测试树的仓库根（= tests/ 的父目录）。**只有这一处**推导 ROOT 的深度，
# 而且它推导的是「本测试树」，不是「真值现场」——现场的位置由 candidates() 列出的候选决定。
REPO_ROOT = os.path.dirname(HERE)

# `.dsh/` 下“哪一份资源在哪”的规矩**只有一份**：`tools/dsh_root.py`
# （顺序：显式覆盖 > 主检出的 `.dsh/` > `<anchor>/.dsh/` > 祖先链）。本文件只负责“缺了是红还是 skip”。
_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import dsh_root  # noqa: E402 —— `.dsh/` 寻址的唯一实现

# 显式覆盖：指向**真值目录**（不是某个文件）。指定了就是**权威**：**不**回落到下面那些自动候选。
GROUND_DIR_ENV = "MMDM_GROUND_DIR"
# 从 anchor 往上找几级。6 级足够覆盖 <repo>/.dsh/wt/<name>（3 级）与将来更深的布局，
# 又不会一路走到盘根去找一个别人的 .dsh/ground。
ANCESTOR_LOOKUPS = 6


class GroundTruthUnavailable(unittest.SkipTest):
    """真值现场**整体不在本机**：干净克隆/换机器时的合法状态 ⇒ 跳过（理由里带全部候选）。

    它是 unittest.SkipTest 的子类：用例里直接调用本模块的 require() 就行，
    不需要自己写 try/except 再 skipTest()。
    """


class GroundTruthBroken(AssertionError):
    """环境坏了，**必须红**：显式指定却不在，或现场在而这次要用的文件不在。

    它是 AssertionError 的子类 ⇒ 在用例里抛出来就是一条失败（不是 skip）。
    """


class GroundSite(object):
    """解析结果：现场根（没有就是 None）+ 找过的**全部**候选（诊断与 skip 理由都用它）。"""

    __slots__ = ("root", "candidates", "override", "main_why")

    def __init__(self, root, candidates, override=None, main_why=None):
        self.root = root                    # str 或 None
        self.candidates = list(candidates)  # [(标签, 路径), ...]
        self.override = override            # 非 None = 用户用 $MMDM_GROUND_DIR 显式指定过
        self.main_why = main_why            # 主检出那条候选为什么没进候选表（None = 进了）

    @property
    def found(self):
        return self.root is not None

    def describe(self):
        """一行、完整、可粘贴的诊断：结论 + 找过的所有候选 + 主检出那一步的结论。"""
        head = ("真值现场 = %s" % self.root) if self.found else "真值现场**没找到**"
        if self.override is not None and not self.found:
            head = ("$%s=%s 不是一个目录" % (GROUND_DIR_ENV, self.override))
        return (head + "；找过的候选（按查找顺序）：" + dsh_root.render(self.candidates)
                + dsh_root.main_note(self.main_why))


def legacy_ground_dir(anchor=REPO_ROOT):
    """历史上的写死深度写法 `dirname(dirname(anchor))/ground`（**只留作诊断与反证**）。

    它在 <repo>/.dsh/wt/<name> 下碰巧指对，在仓库根上指向仓库的父目录 —— 所以它永远只能是
    候选里的最后一名，绝不能是唯一一名。
    """
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(anchor))), "ground")


def candidates(anchor=REPO_ROOT, main=None):
    """找过的**全部**候选，`(标签, 绝对路径)`，顺序 = 查找顺序。

    顺序（**唯一实现**：`tools/dsh_root.py`）：
      ① `$MMDM_GROUND_DIR`（显式覆盖，权威）> ② **`<主检出>/.dsh/ground`**（第一自动候选）>
      ③ `<anchor>/.dsh/ground` > ④ 祖先链（最多 `ANCESTOR_LOOKUPS` 级）> ⑤ 旧布局（写死深度，**最后**）。
    """
    found = dsh_root.candidates(("ground",), anchor=anchor, lookups=ANCESTOR_LOOKUPS, main=main)
    found.append(("旧布局 dirname(dirname(anchor))/ground（写死深度，仅兼容）",
                  legacy_ground_dir(anchor)))
    return found


def site(anchor=REPO_ROOT):
    """解析真值现场；解析不到时 root=None（**不抛**，由 require 决定是红还是 skip）。

    显式覆盖（`$MMDM_GROUND_DIR`）是**权威**：它在就用它，它不在就 root=None（由 require 判**红**）
    —— **不**回落到下面那些自动候选（防的是“我明明指了 X，它却偷偷用了 Y”）。
    """
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    all_candidates = candidates(anchor, main)
    override = os.environ.get(GROUND_DIR_ENV)
    if override:
        root = os.path.abspath(override)
        # 显式指定：**就算它不存在**也照实记下来（require 会据此报红，并把这条列进诊断）。
        return GroundSite(root if os.path.isdir(root) else None, all_candidates, override=root,
                          main_why=main[1])
    for _label, path in all_candidates:
        if os.path.isdir(path):
            return GroundSite(path, all_candidates, main_why=main[1])
    return GroundSite(None, all_candidates, main_why=main[1])


def require(*relparts, **kwargs):
    """要一个真值文件：返回绝对路径；**现场不在 ⇒ SkipTest**；**现场在而文件不在 ⇒ 红**。

    参数：
      * `anchor`（关键字，默认 REPO_ROOT）：从哪棵测试树开始找。
      * `env`（关键字，默认 None）：额外的**文件级**显式覆盖（历史用法，例如 `MMDM_EXPLICIT_FILE_OVERRIDE`）。
        设了却指不到文件 ⇒ 红（显式指定不允许静默降级）。
    """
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
        # ★ 显式指定却不在 ⇒ **红**，不是 skip ★（"环境坏了" ≠ "没有真值"）。
        # 这条纪律写在模块 docstring 里，2026-09-29 由 tests/test_ground_truth_location.py 的
        # test_explicit_ground_dir_that_does_not_exist_is_red 抓出过"漏实现"（当时它被 skip 掉了）。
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
    """**不判定存在性**的路径：现场解析到了就用它，没解析到就按「现场本应在哪」给。

    只给**模块级常量**用（模块导入期抛 SkipTest 会变成 error，而不是 skip —— 那会让整个模块的
    用例一起消失）。真正的门槛必须走 require()：那里「现场不在 ⇒ skip、现场在而文件缺 ⇒ 红」是明确的。
    """
    anchor = kwargs.pop("anchor", REPO_ROOT)
    if kwargs:
        raise TypeError("expected_path() 不认识这些参数：%s" % ", ".join(sorted(kwargs)))
    resolved = site(anchor)
    root = resolved.root
    if root is None:
        # 没解析到：按**本应在哪**给 —— 与寻址同一个顺序（显式覆盖 > 第一自动候选）。
        root = resolved.override or _expected_root(anchor)
    return os.path.join(root, *relparts)


def _expected_root(anchor=REPO_ROOT):
    """现场没解析到时「它本应在哪」 = **第一自动候选**（主检出的 `.dsh/ground`，拿不到就是 `<anchor>/.dsh/ground`）。

    与 require()/site() 同一个顺序（权威仍是显式覆盖 —— 它在候选表里排第一）：
    模块级常量（expected_path / dsh_dir）用它，不许自己拼深度。
    """
    return dsh_root.candidates(("ground",), anchor=anchor, lookups=ANCESTOR_LOOKUPS)[0][1]


def dsh_dir(anchor=REPO_ROOT):
    """仓库的 `.dsh/` 目录（真值现场与别的本机工作区——例如 saba-harness——都在它下面）。

    本机绝对路径（`D:/Koracan/source/cpp/mikumikudream/.dsh`）不许再出现在 tests/ 里：
    换机器/换检出位置它就飘了。这里按定位结果给出（现场不在时退回「本应在哪」，见 expected_path）。
    """
    resolved = site(anchor)
    if resolved.root:
        return os.path.dirname(resolved.root)
    # 现场不在：退回「**本应在哪**」的那一份 .dsh/（第一自动候选的父目录：主检出 > anchor）。
    return os.path.dirname(_expected_root(anchor))


def available(anchor=REPO_ROOT):
    """现场在不在本机（**只看现场根**，是最宽松的判断；用于模块级的 skipUnless 门）。"""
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


# --------------------------------------------------------------------------------------
# 必需但**不可提交**的资产（第三类：缺了就红，**绝不许 skip**）
#
# 与「真值现场」的区别：现场整体不在本机是**合法**的干净克隆状态 ⇒ skip；
# 而这一类的**唯一**消费者是「需要完整人物模型的测试」，它缺了必须**红**，理由是：
#   1. 它是这一整类覆盖的**唯一**用例（用户 2026-09-28 的决定：以后所有需要完整人物模型的测试都用她）；
#      静默跳过 = 这类覆盖变成 0，而 skip 看起来像通过（本文件 §3 记的那个坑的同一形状）；
#   2. 它不可提交是**法律原因**，不是「懒得放」：TDA 模型的条款 Prohibitions #1 写着
#      「不得再分发未处理的原始模型」（Redistributing the unprocessed original model is forbidden），
#      所以它只在本机 <repo>/.dsh/tda/ 下存在（.dsh/ 已被 .gitignore 覆盖，实测 git check-ignore 认得）。
#
# 判据（**会失败的路径**见 tests/test_29_tda_miku_full_character.py）：
#   * 显式指定（$MMDM_TDA_MIKU 文件级 / $MMDM_TDA_DIR 目录级）却不在 ⇒ RequiredAssetMissing ⇒ **红**
#     （**权威**：指定了就绝不回落到祖先猜测 —— 与 MMDM_GROUND_DIR / MMDM_EXPLICIT_FILE_OVERRIDE 同一条纪律）；
#   * 没人显式指定、候选里也找不到 ⇒ RequiredAssetMissing ⇒ **红**，话里带下载地址与全部候选。
# --------------------------------------------------------------------------------------

#: 下载入口（用户的指示）。文件名与解压布局由下载者自己决定，我们只认最终路径。
MIKU_DOWNLOAD_URL = "https://bowlroll.net/file/4576"
#: 目录级显式覆盖（与 $MMDM_GROUND_DIR 同一形状）。
TDA_DIR_ENV = "MMDM_TDA_DIR"
#: **文件**级显式覆盖（与 $MMDM_EXPLICIT_FILE_OVERRIDE 同一形状）。
TDA_MIKU_ENV = "MMDM_TDA_MIKU"
#: 相对 <anchor>/.dsh/ 的路径。
TDA_MIKU_RELPARTS = ("tda", "miku.pmx")


class RequiredAssetMissing(AssertionError):
    """**必需但不可提交**的资产不在本机 ⇒ **红**（绝不许退化成 skip）。

    它是 AssertionError 的子类（不是 SkipTest）：用例里直接调用 require_miku()，
    缺了就是一条失败，不会被 [SKIP-CENSUS] 当成「跳过」。
    """


def miku_override():
    """显式指定（**文件级优先于目录级**）⇒ (标签, 绝对路径)；没人指定 ⇒ None。"""
    declared_file = os.environ.get(TDA_MIKU_ENV)
    if declared_file:
        return ("$%s（显式指定文件）" % TDA_MIKU_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(TDA_DIR_ENV)
    if declared_dir:
        return ("$%s（显式指定目录）" % TDA_DIR_ENV,
                os.path.join(os.path.abspath(declared_dir), TDA_MIKU_RELPARTS[-1]))
    return None


def miku_candidates(anchor=REPO_ROOT, main=None):
    """找过的**全部**候选，(标签, 绝对路径)，顺序 = 查找顺序（诊断与红的话都用它）。

    顺序（**唯一实现**：`tools/dsh_root.py`）：
      ① 显式覆盖（`$MMDM_TDA_MIKU` 文件级 / `$MMDM_TDA_DIR` 目录级；**权威**）>
      ② **`<主检出>/.dsh/tda/miku.pmx`**（第一自动候选）> ③ `<anchor>/.dsh/tda/miku.pmx` >
      ④ 祖先链（最多 `ANCESTOR_LOOKUPS` 级）。
    """
    return dsh_root.candidates(TDA_MIKU_RELPARTS, anchor=anchor, override=miku_override(),
                               lookups=ANCESTOR_LOOKUPS, main=main)


def _describe_miku_candidates(anchor=REPO_ROOT):
    """候选表（按查找顺序，逐条标存在/不存在）+ 主检出那一步的结论。"""
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    return (dsh_root.render(miku_candidates(anchor, main), exists=os.path.isfile)
            + dsh_root.main_note(main[1]))


def miku_path(anchor=REPO_ROOT):
    """解析「完整人物模型」；返回绝对路径或 None（**不抛**，诊断用）。

    **显式指定是权威的**：指定了就只看那一个路径，绝不回落到祖先猜测
    （否则「我明明指了一个错的目录，它却偷偷用了别处的文件」—— 那是最难查的一类假绿）。
    """
    override = miku_override()
    if override:
        return override[1] if os.path.isfile(override[1]) else None
    for _label, path in miku_candidates(anchor):
        if os.path.isfile(path):
            return path
    return None


def _miku_missing_details():
    """红的话的尾部：为什么不在仓库里 + 怎么补 + 为什么它不 skip。"""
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
    """要那份完整人物模型：**任何情形下缺都 ⇒ RequiredAssetMissing（红）**，返回绝对路径。

    没有 skip 这条路 —— 这是用户的明确指示，也是本文件顶上新开的那一类资产的判据。
    """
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
        # “要的文件” = **第一自动候选**（主检出的 .dsh/tda/miku.pmx；拿不到就是 <anchor> 那一条）
        # —— 与寻址同一个顺序，告诉人“该把文件放到哪”。
        % (miku_candidates(anchor)[0][1], _describe_miku_candidates(anchor), _miku_missing_details()))

# --------------------------------------------------------------------------------------
# 第三类之第二份：**标准动作** lamb（`.dsh/lamb/lamb-long.vmd`）—— 与 miku **同一条规矩**：缺 ⇒ **红**，绝不 skip
#
# 与 miku 的关系：**同一档资产、同一条判据**，只是用途不同 ——
#   miku = 「完整人物模型」的标准用例（`require_miku`）；lamb = 「标准动作」的样板（用户 2026-09-29 的决定）。
# 所以这一段是 miku 那一段的**同一个形状**（连措辞口径都对齐：两条链接 + **全部**候选 + 为什么不 skip），
# 定位仍然只有一份实现（`tools/dsh_root.py`：覆盖 → 主检出 → anchor → 祖先），**不另写祖先链**。
#
# 判据（**会失败的路径**见 tests/test_50_lamb_witness.py）：
#   * 显式指定（$MMDM_LAMB_FILE 文件级 / $MMDM_LAMB_DIR 目录级）却不在 ⇒ RequiredAssetMissing ⇒ **红**
#     （**权威**：指定了就绝不回落到祖先猜测 —— 与 miku / MMDM_GROUND_DIR / MMDM_EXPLICIT_FILE_OVERRIDE 同一条纪律）；
#   * 没人显式指定、候选里也找不到 ⇒ RequiredAssetMissing ⇒ **红**，话里带**两条**链接
#     （下载入口 + **密码在视频简介**）与全部候选；
#   * ★ 没有 skip 这条路 ★：它不是「交叉验证参照源」，是「判产品所需」（见 docs/agents/dsh-layout.md §0.1）。
# --------------------------------------------------------------------------------------

#: 下载入口（票面给的）。
LAMB_DOWNLOAD_URL = "https://bowlroll.net/file/30717"
#: ★ 密码在**视频简介**里 ★（缺了它下不动 —— 这条链接必须和下载链接一起出现在红的话里）。
LAMB_PASSWORD_URL = "https://www.nicovideo.jp/watch/sm22498017"
#: 目录级显式覆盖（与 $MMDM_TDA_DIR 同一形状）。
LAMB_DIR_ENV = "MMDM_LAMB_DIR"
#: **文件**级显式覆盖（与 $MMDM_TDA_MIKU 同一形状）。
LAMB_FILE_ENV = "MMDM_LAMB_FILE"
#: 相对 <anchor>/.dsh/ 的路径。**标准件 = 长骨人用那一份**（短骨变体不是本票的标准件）。
LAMB_RELPARTS = ("lamb", "lamb-long.vmd")
#: 下载包里的另一个名字：与标准件**逐字节相同**（本机实测同 sha256）⇒ 改个名就能用。只用在诊断话里。
LAMB_ALT_NAME = "lamb足ボーン長い人用.vmd"
#: 另一个变体（短骨人用）：**不是**标准件，只作诊断时顺带点名。
LAMB_SHORT_VARIANT_NAME = "lamb足ボーン短い人用.vmd"


def lamb_override():
    """显式指定（**文件级优先于目录级**）⇒ (标签, 绝对路径)；没人指定 ⇒ None。"""
    declared_file = os.environ.get(LAMB_FILE_ENV)
    if declared_file:
        return ("$%s（显式指定文件）" % LAMB_FILE_ENV, os.path.abspath(declared_file))
    declared_dir = os.environ.get(LAMB_DIR_ENV)
    if declared_dir:
        return ("$%s（显式指定目录）" % LAMB_DIR_ENV,
                os.path.join(os.path.abspath(declared_dir), LAMB_RELPARTS[-1]))
    return None


def lamb_candidates(anchor=REPO_ROOT, main=None):
    """找过的**全部**候选，(标签, 绝对路径)，顺序 = 查找顺序（诊断与红的话都用它）。

    顺序（**唯一实现**：`tools/dsh_root.py`，与 miku 同一份）：
      ① 显式覆盖（`$MMDM_LAMB_FILE` 文件级 / `$MMDM_LAMB_DIR` 目录级；**权威**）>
      ② **`<主检出>/.dsh/lamb/lamb-long.vmd`**（第一自动候选）> ③ `<anchor>/.dsh/lamb/lamb-long.vmd` >
      ④ 祖先链（最多 `ANCESTOR_LOOKUPS` 级）。
    """
    return dsh_root.candidates(LAMB_RELPARTS, anchor=anchor, override=lamb_override(),
                               lookups=ANCESTOR_LOOKUPS, main=main)


def _describe_lamb_candidates(anchor=REPO_ROOT):
    """候选表（按查找顺序，逐条标存在/不存在）+ 主检出那一步的结论。"""
    anchor = os.path.abspath(anchor)
    main = dsh_root.main_checkout(anchor)
    return (dsh_root.render(lamb_candidates(anchor, main), exists=os.path.isfile)
            + dsh_root.main_note(main[1]))


def lamb_path(anchor=REPO_ROOT):
    """解析「标准动作」；返回绝对路径或 None（**不抛**，诊断用）。

    **显式指定是权威的**：指定了就只看那一个路径，绝不回落到祖先猜测
    （否则「我明明指了一个错的目录，它却偷偷用了别处的文件」—— 那是最难查的一类假绿）。
    """
    override = lamb_override()
    if override:
        return override[1] if os.path.isfile(override[1]) else None
    for _label, path in lamb_candidates(anchor):
        if os.path.isfile(path):
            return path
    return None


def _lamb_missing_details():
    """红的话的尾部：为什么不在仓库里 + 怎么补（两条链接）+ 为什么它不 skip。"""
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
    """要那份标准动作：**任何情形下缺都 ⇒ RequiredAssetMissing（红）**，返回绝对路径。

    与 `require_miku()` **同一条规矩**：同一个模块、同一个 RequiredAssetMissing、同一套候选顺序
    （`tools/dsh_root.py`）—— 没有 skip 这条路，这是票 50 的判据。
    """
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
        # “要的文件” = **第一自动候选**（主检出的 .dsh/lamb/lamb-long.vmd；拿不到就是 <anchor> 那一条）
        # —— 与寻址同一个顺序，告诉人“该把文件放到哪”。
        % (lamb_candidates(anchor)[0][1], _describe_lamb_candidates(anchor), _lamb_missing_details()))

