#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真值现场（`.dsh/ground/`）定位的**唯一**实现 —— tests/ 下所有模块都从这里拿路径。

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

## 定位规则（顺序即优先级）

  ① `$MMDM_GROUND_DIR`（显式覆盖，**目录**）；
  ② `<anchor>/.dsh/ground`（anchor 默认 = 本测试树的仓库根）；
  ③ 从 anchor 往上逐级找 `<p>/.dsh/ground`（最多 ANCESTOR_LOOKUPS 级）；
  ④ 历史上的写死深度写法 `dirname(dirname(anchor))/ground`（兼容旧布局，排在最后）。

## 三条纪律（**会失败的路径**见 tests/test_ground_truth_location.py）

  | 情形 | 行为 |
  |---|---|
  | `$MMDM_GROUND_DIR` 设了但**不是一个目录** | `GroundTruthBroken`（AssertionError）⇒ **红** |
  | 现场解析到了，但这次要用的**具体文件**不在 | `GroundTruthBroken`（AssertionError）⇒ **红** |
  | 现场**整体**找不到（干净克隆 / 没采过） | `GroundTruthUnavailable`（SkipTest）⇒ skip，理由里带**全部候选** |
  | `env="MMDM_HUTAO"` 这类显式**文件**覆盖设了却不存在 | `GroundTruthBroken` ⇒ **红** |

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

# 显式覆盖：指向**真值目录**（不是某个文件）。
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

    __slots__ = ("root", "candidates", "override")

    def __init__(self, root, candidates, override=None):
        self.root = root                    # str 或 None
        self.candidates = list(candidates)  # [(标签, 路径), ...]
        self.override = override            # 非 None = 用户用 $MMDM_GROUND_DIR 显式指定过

    @property
    def found(self):
        return self.root is not None

    def describe(self):
        """一行、完整、可粘贴的诊断：结论 + 找过的所有候选。"""
        head = ("真值现场 = %s" % self.root) if self.found else "真值现场**没找到**"
        if self.override is not None and not self.found:
            head = ("$%s=%s 不是一个目录" % (GROUND_DIR_ENV, self.override))
        return head + "；找过的候选（按查找顺序）：" + "; ".join(
            "%s -> %s%s" % (label, path, "(存在)" if os.path.isdir(path) else "(不存在)")
            for label, path in self.candidates)


def legacy_ground_dir(anchor=REPO_ROOT):
    """历史上的写死深度写法 `dirname(dirname(anchor))/ground`（**只留作诊断与反证**）。

    它在 <repo>/.dsh/wt/<name> 下碰巧指对，在仓库根上指向仓库的父目录 —— 所以它永远只能是
    候选里的最后一名，绝不能是唯一一名。
    """
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(anchor))), "ground")


def candidates(anchor=REPO_ROOT):
    """找过的**全部**候选，`(标签, 绝对路径)`，顺序 = 查找顺序。"""
    anchor = os.path.abspath(anchor)
    found = []
    override = os.environ.get(GROUND_DIR_ENV)
    if override:
        found.append(("$%s（显式指定）" % GROUND_DIR_ENV, os.path.abspath(override)))
    found.append(("<anchor>/.dsh/ground（anchor=%s）" % anchor,
                  os.path.join(anchor, ".dsh", "ground")))
    directory = anchor
    for _ in range(ANCESTOR_LOOKUPS):
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
        found.append(("祖先 %s 下的 .dsh/ground" % directory,
                      os.path.join(directory, ".dsh", "ground")))
    found.append(("旧布局 dirname(dirname(anchor))/ground（写死深度，仅兼容）",
                  legacy_ground_dir(anchor)))
    return found


def site(anchor=REPO_ROOT):
    """解析真值现场；解析不到时 root=None（**不抛**，由 require 决定是红还是 skip）。"""
    all_candidates = candidates(anchor)
    override = os.environ.get(GROUND_DIR_ENV)
    if override:
        root = os.path.abspath(override)
        # 显式指定：**就算它不存在**也照实记下来（require 会据此报红，并把这条列进诊断）。
        return GroundSite(root if os.path.isdir(root) else None, all_candidates, override=root)
    for _label, path in all_candidates:
        if os.path.isdir(path):
            return GroundSite(path, all_candidates)
    return GroundSite(None, all_candidates)


def require(*relparts, **kwargs):
    """要一个真值文件：返回绝对路径；**现场不在 ⇒ SkipTest**；**现场在而文件不在 ⇒ 红**。

    参数：
      * `anchor`（关键字，默认 REPO_ROOT）：从哪棵测试树开始找。
      * `env`（关键字，默认 None）：额外的**文件级**显式覆盖（历史用法，例如 `MMDM_HUTAO`）。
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
        root = resolved.override or os.path.join(os.path.abspath(anchor), ".dsh", "ground")
    return os.path.join(root, *relparts)


def dsh_dir(anchor=REPO_ROOT):
    """仓库的 `.dsh/` 目录（真值现场与别的本机工作区——例如 saba-harness——都在它下面）。

    本机绝对路径（`D:/Koracan/source/cpp/mikumikudream/.dsh`）不许再出现在 tests/ 里：
    换机器/换检出位置它就飘了。这里按定位结果给出（现场不在时退回「本应在哪」，见 expected_path）。
    """
    resolved = site(anchor)
    if resolved.root:
        return os.path.dirname(resolved.root)
    return os.path.join(os.path.abspath(anchor), ".dsh")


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
