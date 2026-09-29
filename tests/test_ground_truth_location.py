#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01 的**元级守卫**：真值现场（`.dsh/ground/`）的定位纪律，以及「跳过 vs 红」的分界。

真值现场不进版本库（ADR-0005），躺在仓库外的 `.dsh/ground/` 下；定位规则**只有一份**
（`tests/ground_truth.py`）。本文件钉住三件事：

## 1. 跳过 vs 红（三条纪律，每条都有会失败的路径）

| 情形 | 行为 |
|---|---|
| `$MMDM_GROUND_DIR` 设了但**不是一个目录** | **红**（显式指定却不在 = 环境坏了，不是"没有真值"） |
| 现场解析到了，但这次要用的**具体文件**不在 | **红**（曾经是静默 skip ⇒「看起来绿」） |
| 现场**整体**找不到（干净克隆） | **跳过**，理由里带**找过的所有候选路径** |
<<<<<<< HEAD
| 主判定说「没现场」，而副判定在任一**钉住的位置**上确实存在（票 53） | **红**（"现场在 X，但定位器看不见它" = **判据自己坏了**，既不是 skip 也不是"环境坏了"） |
| `env="MMDM_WITNESS_MODEL"` 这类显式**文件**覆盖设了却不存在 | **红** |
=======
| `env="MMDM_EXPLICIT_FILE_OVERRIDE"` 这类显式**文件**覆盖设了却不存在 | **红** |
>>>>>>> impl/purge-那份第三方模型见证-那份第三方动作见证

## 2. 元级反证：把真值目录改名/挪走 ⇒ 相关用例必须红

我们**不动** `<repo>/.dsh/ground`（别的 worktree 正在并行用真值），而是用
`$MMDM_GROUND_DIR` 指到一个空目录 —— 对定位代码来说，「目录被改名了」与「显式指到一个空现场」
是同一件事（都会走到"现场解析到了、文件不在"这条红路径）。人工反证跑法（报告里贴了原始输出）：

    MMDM_GROUND_DIR=<空目录>  <py> tests/run_all.py --pattern "test_io_vmd_curve_semantics.py"   # ⇒ 红
    MMDM_GROUND_DIR=<真值根>  <py> tests/run_all.py --pattern "test_io_vmd_curve_semantics.py"   # ⇒ 绿

## 3. 本机有真值现场 ⇒ 本套件要用的每一份真值文件都必须真的在

「本机有真值现场」的标记是**真值现场本身**：那份唯一实现（`ground_truth.site()`）解析到了现场根，
或 `$MMDM_GROUND_DIR` **显式给出**（显式指定却不在 = 「环境坏了」，必须红，不许退化成 skip）。
标记成立时：REQUIRED_TRUTH_FILES 里每一份文件都必须存在 —— 少一个就是**红**，不是那条用例自己
skip（那正是本票要堵的坑）。

★ 票 49（2026-09-30）：旧标记判的是「**祖先链上有一个 `.dsh` 目录**」，那问错了 —— `.dsh/` 下面
还住着别的本机工作区（miku / Qt / vendor），所以**清场只删 `.dsh/ground`、留下 `.dsh/`**（那是清场
的常态、也是目标状态）会让旧标记成立 ⇒ 这一条把「现场整体不在本机」误报成「现场在却缺文件」
⇒ **清场当场变红**，看到的人会以为清场弄坏了东西。判「现场**本身**在不在」才对，而「现场在不在」的
**判定**只有一份实现（`tests/ground_truth.py` 的 `site()`）—— 本文件不再自己写一份**定位器**
（见下面的静态守卫；票 53 的副判定虽然按位置字面量走一遍，但它**不给任何人路径**，只在主判定说
「没有」时回答一个布尔问题，见 §4）。

## 4. ★ 票 53：两个独立判定 + 不一致即红 ★（守卫不许被"被测的解析逻辑一坏就静默跳过"）

合并票 48 与票 49 时撞车 —— 同一条标记，两种修法各有一个洞：

* **委托版**（票 49，原实现）：标记**走** `gt.site()`（唯一实现，候选表演进时自动跟随）。洞 =
  `gt.site()` 若因回归而报"没现场" ⇒ 标记也跟着消失 ⇒ 这条守卫**静默 skip**（"看起来绿"）；
* **自走版**（票 48）：标记**故意不调用**被测的解析逻辑、自己按位置字面量走祖先链。洞 =
  **票 47 已把 `<主检出>/.dsh/ground` 加成第一自动候选** ⇒ 仓库外的工作树里 `gt.site()` 判得到、
  而"从 anchor 走祖先链"判不到 ⇒ 那种布局下**假 skip**。

**裁决**：不要二选一 —— ① **主判定** = `gt.site()`（唯一实现）；② **副判定** = 一份**钉住的位置字面量
表**（`pinned_site_positions()`，与 `tests/test_02_dsh_root.py` 钉住的候选位置**同源**，但**不走**
被测的解析循环）；③ 主判定说"没现场"、而副判定在任一钉住位置上**确实存在** ⇒ **红**（判据自己坏了）；
④ 反向（主判定说"有"而 `require()` 抛）由既有行为覆盖（红）✓。

外加一条**静态守卫**：tests/ 下不许再"自己拼真值路径"（唯一实现只允许在 tests/ground_truth.py 里）。
"""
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

import dsh_root  # noqa: E402  —— `.dsh/` 寻址的**唯一**实现（这里只用来问「主检出根在哪」）
import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现

# 本套件真正会读的真值文件（相对现场根）。**新增用例读了新文件就加到这里**：
# 这份登记表是「本机有现场却少了文件」的唯一入口，漏登记就等于那条用例退回"自己 skip"。
REQUIRED_TRUTH_FILES = (
    # ★ 票 51 删掉的五条（**不是漏登记**）★
    #   ("那份第三方动作见证") / ("那份第三方烘焙见证") / ("那份第三方模型见证","那份第三方模型见证") / ("_recon","那份第三方模型见证的独立解析结果") /
    #   ("oracle","oracle.jsonl")：那五份都是**第三方**派生的真值/资产（ADR-0005 不可入库）。
    #   按用户 2026-09-29 的决定，它们的**消费者一条也不剩**（读到它们的用例改了/删了）⇒
    #   它们不再是「本机有现场却少了文件」的入口。**不许**因为"现场还在"加回来。
    # ★ 票 52 删掉的两条（**不是漏登记**）★
    #   ("collect2","cam-authored.vmd") 与 ("collect2","cam-authored-2.vmd")：这两份已入库成
    #   assets/mmd-authored/，而 test_04c / test_17 / test_23 / test_24 / test_32 / test_34 / test_36
    #   改读**库内**字节 ⇒ 它们不再是「本机有现场却少了文件」的入口（现场被清掉也不该因此红）。
    #   **不许**因为"现场还在"加回来（与上面票 48 那两条同一条规矩）。
    ("collect2", "ikon-nocam", "ikon-nocam.vmd"),               # test_fixture_channel_discipline
    ("collect2", "ikoff-nocam", "ikoff-nocam.vmd"),             # test_fixture_channel_discipline
    # ★ 票 48 删掉的两条（**不是漏登记**）★
    #   ("collect","append-translate","out","oracle.jsonl") 与 ("collect","sdef-skin","out","oracle.vertices.jsonl")：
    #   这两份采集已入库成 assets/oracle/{append-translate,sdef-skin}/，而 test_c3 / test_14 改读库内字节 ⇒
    #   它们不再是「本机有现场却少了文件」的入口（现场被清掉也不该因此红）。**不许**因为"现场还在"加回来。
    #   合并裁决（tech lead）：票 49 与本票在这一处撞车 ⇒ 保留本票的**删条**、取票 49 的 `site_marker` 实现；
    #   本票原带的那条新用例与票 49 的第一条正控**等价**，合并时按冗余去掉（覆盖未减）。
)

# =====================================================================================
# ★ 票 53：两个独立判定 + 不一致即红 ★
#
# 由来（合并票 48 / 49 时撞车）：同一条标记有两种修法，各有一个洞 ——
#   * **委托版**（票 49）：标记走 `gt.site()`（候选表演进时自动跟随）。洞 = 解析逻辑一回归，
#     标记也跟着说"没现场" ⇒ 这条守卫**静默 skip**（"看起来绿"）；
#   * **自走版**（票 48）：标记自己按位置字面量走祖先链、故意不调用被测的解析逻辑。洞 = 票 47 已把
#     `<git-common-dir>/../.dsh/ground` 加成**第一自动候选** ⇒ 仓库外的工作树里 `gt.site()` 判得到、
#     祖先链判不到 ⇒ **假 skip**。
#
# 裁决：不要二选一 —— 主判定（`gt.site()`，唯一实现） + 副判定（钉住的位置字面量表），**不一致 ⇒ 红**。
# =====================================================================================

#: 现场在 `.dsh/` 下的相对位置（**字面量**）—— 与 `tests/test_02_dsh_root.py` 钉住的候选位置**同源**。
PINNED_SITE_SUBPARTS = (".dsh", "ground")
#: ★ 钉住的祖先级数 ★ 写死在这里（契约值 = `dsh_root.ANCESTOR_LOOKUPS`），**不**去问它：
#: 副判定的意思就是"那边改了这份表也不跟着飘"；两者不一致由
#: `test_the_pinned_table_is_the_same_positions_as_the_addressing_contract` 当场判红。
PINNED_ANCESTOR_LOOKUPS = 6


class SiteGuardDisagreement(AssertionError):
    """★ 两个独立判定不一致 ⇒ **红** ★（票 53）—— 既不是 skip，也不是"环境坏了"，而是**判据自己坏了**。

    是 `AssertionError`（**不是** `SkipTest`）⇒ 抛出来就是一条失败，[SKIP-CENSUS] 也不会把它数成跳过。
    与 `gt.GroundTruthBroken` 分开两个类型是有意的：那一个说的是"现场/文件不在 = 环境坏了"，
    这一个说的是"现场明明在，定位器却说不在 = 判据坏了"（与"自证不算证据"同族：
    **一条能被被测对象的回归静默废掉的守卫，不是守卫**）。
    """


def pinned_site_positions(anchor=None):
    """★ 副判定（票 53）★ 按**钉住的位置字面量**列出「真值现场可能在哪」：`[(label, 绝对路径), ...]`。

    与主判定（`gt.site()`）**同源但不同实现** —— 这正是它能当独立判据的原因：

      * 位置是**写死的字面量**（`<锚点>/.dsh/ground`），**不**经过被测的解析循环（`gt.site()` 的
        "逐条候选过存在性检查"，以及它依赖的 `dsh_root.candidates()` 候选表）；
      * 它**不给任何人路径**：取真值文件仍然只有 `gt.require()` 一条路（见模块 docstring §4）；
      * 锚点只有两个来源：`anchor` 自己（+ 往上 `PINNED_ANCESTOR_LOOKUPS` 级）与 `<git-common-dir>/..`（主检出）
        —— 后者走 `dsh_root.main_checkout()`（`.dsh/` 寻址的**唯一**实现；连 git 那一步也不许有第二份），
        它只回答"主检出根在哪"，**不**回答"现场在不在"；
      * 顺序与 `tools/dsh_root.py` 的契约、`tests/test_02_dsh_root.py` 钉住的候选位置一致：
        ② `<git-common-dir>/../.dsh/ground`（第一自动候选）> ③ `<anchor>/.dsh/ground` > ④ 祖先链 >
        ⑤ 旧布局 `dirname(dirname(anchor))/ground`（写死深度，仅兼容，**排在最后**）。

    ★ 票 47 的教训写在这里 ★：**只**走 anchor 的祖先链会**假 skip** —— 工作树在仓库外时现场只在
    主检出，"从 anchor 往上找"碰不到它。所以主检出那一条**必须**在表里（票 47 已把它加成第一自动候选）。

    ★ 表空 = 副判定被静默关掉 = 有问题 ★（它永远至少有 `<anchor>/.dsh/ground` 那一条）：但它**不**在这里
    额外改 `site_marker()` 的结论（**红只由"两个判定冲突"触发**，见 `_judge_the_missing_site()`）—— 表空 / 漏条由
    `test_the_pinned_table_is_the_same_positions_as_the_addressing_contract` 当场判红并说明
    （把表整表 patch 成空 ⇒ 只有那一条红，其余全绿）。
    """
    anchor = os.path.abspath(gt.REPO_ROOT if anchor is None else anchor)
    positions = []
    main_root = dsh_root.main_checkout(anchor)[0]     # 只问"主检出根在哪"，不问"现场在不在"
    if main_root:
        positions.append(("主检出/.dsh/ground（第一自动候选；与 tests/test_02_dsh_root.py 钉住的②同一位置）",
                          os.path.join(main_root, *PINNED_SITE_SUBPARTS)))
    positions.append(("<anchor>/.dsh/ground（anchor=%s）" % anchor,
                      os.path.join(anchor, *PINNED_SITE_SUBPARTS)))
    directory = anchor
    for _ in range(PINNED_ANCESTOR_LOOKUPS):
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
        positions.append(("祖先 %s 下的 .dsh/ground" % directory,
                          os.path.join(directory, *PINNED_SITE_SUBPARTS)))
    # 旧布局（写死深度）：形状**只**许从 gt.legacy_ground_dir() 拿 —— tests/ 下不许再手写
    # `dirname(dirname(...))/ground`（NoHandRolledGroundLocatorTest 静态判红，票 01）。
    positions.append(("旧布局 dirname(dirname(anchor))/ground（写死深度，仅兼容）",
                      gt.legacy_ground_dir(anchor)))
    return positions


def _judge_the_missing_site(anchor, resolved):
    """主判定说"没现场"之后的**副判定**：钉住的位置上真有现场 ⇒ 红（判据自己坏了）；都没有 ⇒ None。

    None = 现场整体不在本机（干净克隆）⇒ 这条守卫**合法地**跳过（理由里带主判定的全部候选）。

    ★ 表空（= 副判定被关掉）不在这里额外改结论 ★：**红只由"两个判定冲突"触发**。
    证法：`test_counterproof_b_...` 把表整表 patch 成空 ⇒ 标记照旧 = 主判定的现场根（既有 11 条全绿）；
    而表空**本身**是缺陷 ⇒ 由 `test_the_pinned_table_is_the_same_positions_as_the_addressing_contract`
    当场判**红**并说明（把表整表 patch 成空 ⇒ 只有那一条红）—— 所以那个世界里这条守卫也不是静默的。
    """
    positions = pinned_site_positions(anchor)
    existing = [(label, path) for label, path in positions if os.path.isdir(path)]
    if not existing:
        return None
    # 同一个现场可能被多条钉住的位置命中（主检出 / 祖先 / 旧布局）：去重后才好读。
    paths = []
    for _label, path in existing:
        if path not in paths:
            paths.append(path)
    found = "、".join(paths)
    table = dsh_root.render(positions, exists=os.path.isdir)
    raise SiteGuardDisagreement(
        "★ 判据自己坏了 ★ 真值现场在 %s，但定位器看不见它 —— 两个独立判定不一致 ⇒ **红**"
        "（这既不是 skip，也不是「环境坏了」）。\n"
        "  · 主判定（唯一实现 `gt.site()`）：%s\n"
        "  · 副判定（钉住的位置**字面量**表；与 tests/test_02_dsh_root.py 钉住的候选位置同源）：%s\n"
        "  · 钉住的位置全表（%d 条，逐条标存在/不存在）：%s\n"
        "  含义：现场明明在这些钉住的位置上，主判定却报「没现场」⇒ 定位器（tests/ground_truth.py 的 "
        "site()/candidates()）或它依赖的候选表（tools/dsh_root.py）**回归了**。\n"
        "  修法：查 site()/candidates() 的候选表与存在性检查；★ 不许把这条守卫改成「主判定说没有就 "
        "skip」★ —— 一条能被被测对象的回归静默废掉的守卫不是守卫（静默 skip 看起来像通过）。"
        % (found, resolved.describe(), table, len(positions), table))


def site_marker(anchor=None):
    """「本机有真值现场这回事」的标记 —— 判的是**真值现场本身**，不是「祖先里有个 `.dsh`」。

    返回：解析到的现场根（现场在时）；`$MMDM_GROUND_DIR` 给出的那个路径（**不管它在不在** ——
    显式指定是「环境坏了」那一档，必须红，不许在这里退化成 skip）；None = 现场整体不在本机、
    也没人显式指定 ⇒ 干净克隆，这条守卫合法地跳过。

    ★ 票 49 改的（旧标记是个坑）★ 旧标记问的是「祖先链上有没有一个 `.dsh` 目录」。那问错了：
    `.dsh/` 下面还住着 miku / Qt / vendor，**清场删 `.dsh/ground` 而留下 `.dsh/` 是常态**，
    旧标记于是把「现场整体不在本机」误判成「现场在却缺文件」⇒ 常态清场把这条守卫打红。

    ★ 票 53 加的第二道（守卫不许被"被测的解析逻辑一坏就静默跳过"）★ 主判定仍是那份**唯一实现**
    （`gt.site()`：候选表演进时自动跟随，本文件不自己写**定位器**），但主判定说"没现场"时**不再直接
    返回 None** —— 先让副判定（`pinned_site_positions()`：钉住的位置字面量表）复核一遍，任一钉住位置
    上现场确实在 ⇒ `SiteGuardDisagreement`（**红**：判据自己坏了），不是 skip。代价写明：定位器若坏到
    解析不出真值现场，这条守卫会跟着 skip —— 但它**不再是无声的**：那种坏法会让所有 `gt.require` 用例
    一起响亮跳过，`[SKIP-CENSUS]` 逐条打印全部候选（skip 基线 0 条，见 docs/agents/test-disciplines.md ②）；
    而"解析逻辑自己坏了"这一种被副判定从 skip 里**摘出来判红**。
    """
    anchor = gt.REPO_ROOT if anchor is None else anchor
    override = os.environ.get(gt.GROUND_DIR_ENV)
    if override:
        # 显式指定**就是**「有现场这回事」：它在不在由 require() 判（不在 ⇒ GroundTruthBroken ⇒ 红）。
        return os.path.abspath(override)
    resolved = gt.site(anchor)
    if resolved.found:
        return resolved.root
    return _judge_the_missing_site(anchor, resolved)


@contextlib.contextmanager
def env(name, value):
    """临时改一个环境变量（value=None = 删掉它），无论成败都还原。"""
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
    """定位：规范位置优先，旧写法（写死深度）只作最后一名候选。"""

    def test_the_canonical_site_wins_over_the_legacy_depth_expression(self):
        resolved = gt.site(gt.REPO_ROOT)
        if not resolved.found:
            # 干净克隆：跳过**必须**打印原因与它找过的所有候选（票 01 的验收就是这个）。
            self.skipTest("真值现场整体不在本机（干净克隆）。" + resolved.describe())
        self.assertTrue(resolved.root.endswith(os.path.join(".dsh", "ground")),
                        "现场必须解析到某个 <X>/.dsh/ground：" + resolved.describe())
        # gt.REPO_ROOT 是**本测试树**（集成树里是 <repo>/.dsh/wt/<name>）：在工作树里
        # dirname(dirname(ROOT))/ground **碰巧**指对，所以必须从**仓库根**看差别 —— 那里旧写法指向
        # 仓库的**父目录**（= master 上那 5 条用例永远 skip 的原因），而候选② 直接命中。
        repo_root = os.path.dirname(os.path.dirname(resolved.root))     # 现场 = <repo>/.dsh/ground
        self.assertEqual(gt.site(repo_root).root, resolved.root, "从仓库根也必须命中同一个现场")
        self.assertNotEqual(gt.legacy_ground_dir(repo_root), resolved.root,
                            "旧写法 dirname(dirname(<repo>))/ground 指向仓库的**父目录**")
        self.assertEqual(resolved.candidates[-1][1], gt.legacy_ground_dir(gt.REPO_ROOT),
                         "旧写法只许当最后一名候选（兼容旧布局）")

    def test_the_legacy_expression_alone_misses_a_repo_root_shaped_tree(self):
        """★ 反证 ★：造一棵「仓库根」形状的树，旧写法会解析到它的**父目录** ⇒ 那边没有真值文件。

        这正是 master 上那 5 条用例永远 skip 的原因：它们按 dirname(dirname(ROOT))/ground 找，
        在仓库根上就是仓库的父目录。
        """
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
                             "旧写法在这个锚点上解析到父目录（本机恰好存在才会绿）：%s" % legacy)
            self.assertNotEqual(os.path.dirname(os.path.dirname(found)), legacy)


class SkipVersusRedTest(unittest.TestCase):
    """★ 三条纪律 ★ 每条都有会失败的路径（票 01 的验收：先红 → 修好 → 转绿）。"""

    def test_explicit_ground_dir_that_does_not_exist_is_red(self):
        bogus = os.path.join(gt.REPO_ROOT, "build", "no-such-ground-site")
        with env(gt.GROUND_DIR_ENV, bogus):
            with self.assertRaises(gt.GroundTruthBroken) as caught:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd")
            text = str(caught.exception)
        self.assertIn(gt.GROUND_DIR_ENV, text)
        self.assertIn("找过的候选", text)

    def test_an_empty_ground_dir_is_red_not_a_silent_skip(self):
        """★ 元级反证 ★：$MMDM_GROUND_DIR=<空目录>（= 真值目录被改名/搬走的等价效果）⇒ **红**。"""
        with tempfile.TemporaryDirectory() as empty:
            with env(gt.GROUND_DIR_ENV, empty):
                for relative in (("collect2", "ikon-nocam", "ikon-nocam.vmd"),
                                 ("collect2", "ikoff-nocam", "ikoff-nocam.vmd")):
                    with self.assertRaises(gt.GroundTruthBroken) as caught:
                        gt.require(*relative)
                    self.assertIn("但这次要用的文件不在", str(caught.exception))

    def test_pointing_at_the_real_site_is_green(self):
        resolved = gt.site(gt.REPO_ROOT)
        if not resolved.found:
            self.skipTest("真值现场整体不在本机。" + resolved.describe())
        with env(gt.GROUND_DIR_ENV, resolved.root):
            # 嵌套子目录那一路：票 52 换过一次试样（cam-authored.vmd 入库了），票 51 又换了一次
            # （_recon/那份第三方模型见证的独立解析结果 是第三方派生数据，按政策移除）⇒ 用**仍然登记在册**的嵌套文件，
            # 判据不变（指向真现场时 require 必须给出一条真实存在的路径）。
            self.assertTrue(os.path.isfile(gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd")))
            self.assertTrue(os.path.isfile(gt.require("collect2", "ikoff-nocam", "ikoff-nocam.vmd")))

    def test_a_missing_site_skips_and_prints_every_candidate(self):
        """干净克隆：跳过，但理由里必须有**它找过的所有候选路径**。"""
        with tempfile.TemporaryDirectory() as lonely:
            with env(gt.GROUND_DIR_ENV, None):
                with self.assertRaises(gt.GroundTruthUnavailable) as caught:
                    gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", anchor=lonely)
                text = str(caught.exception)
        self.assertIn("找过的候选", text)
        for _label, path in gt.candidates(lonely):
            self.assertIn(path, text, "skip 理由里少了候选路径：%s" % path)

    def test_an_explicit_file_override_that_is_missing_is_red(self):
        # 判据与文件名无关：env= 的**文件级显式覆盖**设了却不在 ⇒ 红（显式指定永不静默降级）。
        # 用一个自造的名字（票 51 之前这里借的是第三方模型的名字）。
        name = "MMDM_EXPLICIT_FILE_OVERRIDE"
        with env(name, os.path.join(gt.REPO_ROOT, "build", "no-such-model.pmx")):
            with self.assertRaises(gt.GroundTruthBroken) as caught:
                gt.require("collect2", "ikon-nocam", "ikon-nocam.vmd", env=name)
            self.assertIn(name, str(caught.exception))


class RequiredTruthFilesTest(unittest.TestCase):
    """本机有真值现场 ⇒ 本套件要用的每一份真值文件都必须真的在（少一个 = 红，不是 skip）。"""

    def test_every_required_truth_file_exists_when_the_site_marker_is_present(self):
        marker = site_marker()
        if marker is None:
            # 现场整体不在本机（干净克隆 / 还没采过）是**合法**状态 ⇒ 跳过，理由里带全部候选。
            self.skipTest("真值现场整体不在本机（干净克隆？采集流程见 docs/mmd-oracle-refresh.md），"
                          "也没设 $%s；本套件要用的真值文件有 %d 份。%s"
                          % (gt.GROUND_DIR_ENV, len(REQUIRED_TRUTH_FILES),
                             gt.site(gt.REPO_ROOT).describe()))
        problems = []
        for relative in REQUIRED_TRUTH_FILES:
            try:
                gt.require(*relative)
            except gt.GroundTruthUnavailable as exc:
                problems.append("现场标记成立（%s）却整体解析不到：%s" % (marker, exc))
            except gt.GroundTruthBroken as exc:
                problems.append(str(exc))
        self.assertEqual(problems, [], "现场标记成立（%s），但这些真值文件不在（补齐它们，或删掉用例里"
                                       "对它的依赖，或把 $%s 指到该指的地方）：\n  "
                                       % (marker, gt.GROUND_DIR_ENV) + "\n  ".join(problems))


class SiteMarkerJudgesTheSiteNotTheDshDirTest(unittest.TestCase):
    """★ 坑 1 的反证（票 49）★ `.dsh/` 在、`.dsh/ground` 不在（= 清场的**常态**）⇒ 标记必须**不成立**。

    改前：标记问「祖先链上有没有 `.dsh`」⇒ 这棵树上成立 ⇒ RequiredTruthFilesTest 会去要真值文件、
    在干净克隆里要不到 ⇒ **红**（把清场的常态误报成「现场在却缺文件」）。
    改后：标记问「真值现场本身在不在」⇒ 不成立 ⇒ 那一条合法地跳过（理由里带全部候选）。

    ★ 会失败的路径 ★：把 `site_marker()` 改回「祖先里有 `.dsh`」⇒ 第一条立刻红（返回的是 `.dsh`
    而不是 None）；把 `$MMDM_GROUND_DIR` 那一支删掉 ⇒ 第二条立刻红。
    """

    def test_a_dsh_dir_without_ground_is_not_a_site_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            # 一棵「集成工作树」形状的树：`.dsh/` 里还住着 miku / vendor（清场后仍在），但 ground 没了。
            anchor = os.path.join(tmp, "proj", ".dsh", "wt", "trap")
            os.makedirs(anchor)
            os.makedirs(os.path.join(tmp, "proj", ".dsh", "miku"))
            os.makedirs(os.path.join(tmp, "proj", ".dsh", "vendor"))
            self.assertTrue(os.path.isdir(os.path.join(tmp, "proj", ".dsh")),
                            "前提：这棵树里 `.dsh/` 是有的（清场只删 ground）")
            self.assertFalse(os.path.isdir(os.path.join(tmp, "proj", ".dsh", "ground")),
                             "前提：`.dsh/ground` 不在（这就是清场后的常态）")
            with env(gt.GROUND_DIR_ENV, None):
                self.assertIsNone(site_marker(anchor),
                                  "`.dsh/` 在而 `.dsh/ground` 不在 ⇒ 真值现场不在本机 ⇒ 标记必须不成立"
                                  "（否则常态化清场会被这条守卫打红）")

    def test_an_explicit_ground_dir_keeps_the_marker_present_even_when_it_is_empty(self):
        """`$MMDM_GROUND_DIR` 显式给出（哪怕指到空目录）⇒ 标记**成立** ⇒ 缺文件是**红**，不是 skip。"""
        with tempfile.TemporaryDirectory() as empty:
            with env(gt.GROUND_DIR_ENV, empty):
                self.assertEqual(site_marker(), os.path.abspath(empty),
                                 "显式指定 = 「环境坏了」那一档，必须让守卫去判（红），不许退化成 skip")


def _resolver_that_sees_nothing(anchor=gt.REPO_ROOT):
    """★ 反证专用 ★ 一个"主判定说没现场"的替身（候选表、主检出那一步、别处一概照旧）。"""
    anchor = os.path.abspath(anchor)
    return gt.GroundSite(None, gt.candidates(anchor),
                         main_why="反证①：gt.site() 被**单点** patch 成「找不到」")


class TheTwoJudgementsMustAgreeTest(unittest.TestCase):
    """★ 票 53 ★ 主判定（`gt.site()`）与副判定（钉住的位置字面量表）**不一致 ⇒ 红**。

    会失败的路径（每条都在下面；原始输出见票面 Comments）：
      * **正控**：正常布局 ⇒ 主副一致 ⇒ 标记 = 主判定的现场根，而且那个根就在钉住的位置上；
      * **反证①**：**只**把 `gt.site()` 单点 patch 成"找不到"（monkeypatch，别处一概不动）⇒ 必须
        `SiteGuardDisagreement`（**红**），消息点名"现场在 X，但定位器看不见它"；同一条在**临时树**上
        再跑一遍（不依赖本机布局 ⇒ 干净克隆里也不 skip）；
      * **反证②**：把钉住的位置表**整表** patch 成空 ⇒ **一条既有结论都不变**（证明红只由"两个判定冲突"触发）；
        表空**本身**是缺陷（副判定被关掉），但它由下面那条**钉住**用例判红并说明；
      * **钉住**：位置表与 `tools/dsh_root.py` 的候选顺序、`tests/test_02_dsh_root.py` 钉住的位置
        **逐条同位置同顺序**（同源），但实现**不是**同一份代码。
    """

    def test_the_positive_control_the_two_judgements_agree_on_the_normal_layout(self):
        """正控：正常布局 ⇒ 主副一致（标记 = 主判定的现场根 = **钉住的位置** ②（主检出）或 ③（anchor））。

        这里**不**去问那张表（表的内容由 `test_the_pinned_table_is_the_same_positions_...` 钉住），
        只用同一批**位置字面量**算一遍 —— 这样"把表整表 patch 成空"（反证②）也改不了这一条的结论：**红
        只能由"两个判定冲突"触发**。
        """
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("真值现场整体不在本机（干净克隆）。" + resolved.describe())
            marker = site_marker()
            main_root = dsh_root.main_checkout(gt.REPO_ROOT)[0]
        literals = [os.path.join(gt.REPO_ROOT, *PINNED_SITE_SUBPARTS)]
        if main_root:
            literals.append(os.path.join(main_root, *PINNED_SITE_SUBPARTS))
        self.assertEqual(marker, resolved.root, "正常布局：标记 = 主判定（gt.site）解析到的现场根")
        self.assertIn(marker, literals,
                      "正常布局：现场必须落在**钉住的位置** ②（主检出）/③（anchor）上 ⇒ 主副一致"
                      "（副判定的表里就有这两条，见下面那条钉住用例）：%s" % literals)

    def test_counterproof_a_a_single_point_patch_of_the_resolver_turns_the_guard_red(self):
        """★ 反证① ★ **只**把 `gt.site()` 单点 patch 成"找不到" ⇒ 那条守卫必须**红**（真布局）。"""
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("真值现场整体不在本机（干净克隆）—— 钉住的位置上也没有现场，本条没有前提。"
                              + resolved.describe())
            with mock.patch.object(gt, "site", _resolver_that_sees_nothing):
                with self.assertRaises(SiteGuardDisagreement) as caught:
                    site_marker()
        text = str(caught.exception)
        self.assertIn("但定位器看不见它", text, "红的话必须点名「现场在 X，但定位器看不见它」：%s" % text)
        self.assertIn(resolved.root, text, "红的话必须点名现场在哪：%s" % text)
        self.assertIn("gt.site()", text, "红的话必须点名是主判定说的「没有」：%s" % text)
        # ★ 去重规则 ★ 同一个现场会被**多条**钉住的位置命中（主检出 / 祖先 / 旧布局）：红的话里
        # 它**只许点名一次**（否则同一个路径会重复三次——四次，读不出重点）。
        self.assertEqual(text.splitlines()[0].count(resolved.root), 1,
                         "红的话里那个现场只许点名一次（去重规则）：%s" % text.splitlines()[0])

    def test_counterproof_a_holds_on_a_built_tree_not_only_on_this_machine(self):
        """★ 反证① 的机器版 ★ 造一棵树、把现场放在**钉住的位置**（`<anchor>/.dsh/ground`）上 ⇒
        单点 patch `gt.site()` 必须红。这一条**不依赖本机布局**（干净克隆里也跑得动、不 skip）。
        """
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
        self.assertIn("但定位器看不见它", text)
        self.assertIn(os.path.join(os.path.abspath(tmp), ".dsh", "ground"), text,
                      "红的话必须点名那个钉住的位置：%s" % text)

    def test_counterproof_b_an_empty_pinned_table_does_not_change_the_normal_conclusion(self):
        """★ 反证② ★ 把钉住的位置表**整表** patch 成空 ⇒ **不许**改变正常布局的结论。

        正常布局下主判定看得见现场 ⇒ 标记在 `resolved.found` 那一支就返回了，副判定**根本不被咨询**
        ⇒ 表空与否结论相同 —— 这证明**红只由"两个判定冲突"触发**（不是"表被用过"就红）。

        ★ 表空**本身**是缺陷 ★（表永远至少有 `<anchor>/.dsh/ground` 那一条），但它由
        `test_the_pinned_table_is_the_same_positions_as_the_addressing_contract` 当场判**红**并说明
        （把表整表 patch 成空 ⇒ 只有那一条红，其余全绿）—— **不**在这里把"表空"偷偷
        变成红，否则这条反证的判据（"红只由冲突触发"）就被搅浑了。
        """
        with env(gt.GROUND_DIR_ENV, None):
            resolved = gt.site(gt.REPO_ROOT)
            if not resolved.found:
                self.skipTest("真值现场整体不在本机（干净克隆）。" + resolved.describe())
            expected = site_marker()
            self.assertEqual(expected, resolved.root)
            with mock.patch(__name__ + ".pinned_site_positions", return_value=[]):
                self.assertEqual(site_marker(), expected,
                                 "表空**不许**改变正常布局的结论（红只由两个判定冲突触发）")

    def test_the_pinned_table_is_the_same_positions_as_the_addressing_contract(self):
        """★ 钉住 ★ 副判定的位置表与 `tools/dsh_root.py` 的候选顺序同序；与 `tests/test_02_dsh_root.py`
        钉住的候选位置同位置（**同源**）。但实现**不是**同一份代码（主判定走解析循环，副判定走字面量）。

        ★ 布局无关（票 53 修订）★ 这里**不许手算条数** —— 旧版那条
        `len(positions) == 2 + PINNED_ANCESTOR_LOOKUPS + 1` 只在**够深**的锚点下成立：祖先链**在盘根截断**，
        锚点越浅条数越少（主检出里 anchor == 主检出 ⇒ 2 + 4 + 1 = **7**），于是同一条判决随
        "你在哪棵树里跑"翻转（实测 `7 != 9`，master 当场红）。一条**能被未声明参数（"你在哪棵树里跑"）
        翻转**的判决不是判决 ⇒ 现在判的是**位置逐条相等（含顺序）+ 去重规则**，条数从比较里自然落出来。

        会失败的路径：把表里两条**调换**、或**删掉一条** ⇒ 下面第一条断言立刻红（原始输出见票面 Comments）。
        """
        anchor = gt.REPO_ROOT
        with env(gt.GROUND_DIR_ENV, None):
            positions = pinned_site_positions(anchor)
            primary = gt.candidates(anchor)
            main_root, why = dsh_root.main_checkout(anchor)
        self.assertIsNotNone(main_root, "本机这棵树必须解析出主检出（%s）" % why)
        # ① 位置**逐条**相等（数量 / 次序 / 去重形态全在里面 —— 删一条、漏一条、换次序都在这条上红）
        self.assertEqual([path for _label, path in positions], [path for _label, path in primary],
                         "副判定的位置表必须与主判定的候选表**逐条同位置同顺序**（同源）；"
                         "**表空 / 漏条 / 次序不对本身就是缺陷**（副判定被静默关掉或看错位置 ⇒ "
                         "主判定一坏就没人复核了）：\n  表   = %s\n  候选表 = %s" % (positions, primary))
        # ②③④⑤ 的顺序契约（与 `tests/test_02_dsh_root.py` 钉的 ②>③>④>⑤ 同一份；**不**写死条数）：
        self.assertEqual(positions[0][1], os.path.join(main_root, ".dsh", "ground"),
                         "②主检出必须是**第一个**位置（票 47；test_02_dsh_root.py 钉的就是它）：%s" % positions)
        self.assertEqual(positions[1][1], os.path.join(anchor, ".dsh", "ground"),
                         "③anchor 必须**紧跟**在②之后：%s" % positions)
        self.assertEqual(positions[-1][1], gt.legacy_ground_dir(anchor),
                         "⑤旧布局（写死深度，仅兼容）必须是**最后**一个位置：%s" % positions)
        # ④ 中间那一段是**祖先链**（几级随锚点深浅 —— **不算**）：每条都必须落在 anchor 上面的目录下
        for _label, path in positions[2:-1]:
            parent = os.path.dirname(os.path.dirname(path))
            # `os.path.join(parent, "")` = "parent 以分隔符结尾"（**盘根** D:\ 不能再补一个 sep）
            self.assertTrue(os.path.abspath(anchor).startswith(os.path.join(parent, "")),
                            "④祖先链里这条不在 anchor 上面：%s（全表 = %s）" % (path, positions))
        # ★ 去重规则（**显式** —— 不隐含在算术里）★ 表**不**去重、与候选表同形：②主检出与 ③anchor
        # **永远各自占一条**；只有 anchor 就是主检出（在主检出里跑）时它们才指同一个路径 —— 那时**也不合并成一条**。
        if os.path.abspath(anchor) == os.path.abspath(main_root):
            self.assertEqual(positions[0][1], positions[1][1],
                             "anchor 就是主检出 ⇒ ②③指同一个路径，但两条**都要在**（表不去重）：%s" % positions)
        else:
            self.assertNotEqual(positions[0][1], positions[1][1],
                                "anchor 不是主检出 ⇒ ②③必须是**两个不同**的位置：%s" % positions)
        self.assertEqual(PINNED_ANCESTOR_LOOKUPS, dsh_root.ANCESTOR_LOOKUPS,
                         "祖先级数写死在这里 = 与 dsh_root 的契约同值；那边改了的话这条要**红**，"
                         "而不是副判定偷偷跟着飘")


def _is_dirname_call(node):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "dirname")


def _is_dirname_of_dirname(node):
    return _is_dirname_call(node) and len(node.args) == 1 and _is_dirname_call(node.args[0])


def _ground_words(node):
    """调用里出现的字面量 `"ground"` / `".dsh"`（用来把"定位真值"与"求仓库根"区分开）。"""
    return {argument.value for argument in node.args
            if isinstance(argument, ast.Constant) and argument.value in ("ground", ".dsh")}


def _is_absolute_path_literal(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and bool(re.match(r"^([A-Za-z]:[\\/]|//)", node.value)))


class NoHandRolledGroundLocatorTest(unittest.TestCase):
    """★ 静态守卫 ★：tests/ 下不许再自己拼真值路径（唯一实现在 tests/ground_truth.py）。

    判的是 **AST 里的调用**，不是散文：注释/文档里提旧写法（说明"为什么改"）不算违规。
    两种违规：
      * `os.path.join(os.path.dirname(os.path.dirname(...)), "ground", ...)` —— 写死工作树深度；
        （注意：`os.path.join(os.path.dirname(os.path.dirname(__file__)), "build", ...)` 这类
         **求仓库根**的惯用法不在范围内 —— 它不定位真值现场。所以必须同时出现 "ground"/".dsh"。）
      * 以写死的本机绝对路径（`D:/...`）开头的 `os.path.join(...)`。
    """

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
                        offenders.append("%s:%d 用写死深度的 dirname(dirname(...)) 定位真值"
                                         % (os.path.basename(path), node.lineno))
                        break
                    if _is_absolute_path_literal(argument):
                        offenders.append("%s:%d 用本机绝对路径 %r 拼路径（定位请走 ground_truth）"
                                         % (os.path.basename(path), node.lineno, argument.value))
                        break
        self.assertEqual(offenders, [],
                         "真值现场/本机路径的定位只许在 tests/ground_truth.py 里：\n  "
                         + "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main(verbosity=2)
