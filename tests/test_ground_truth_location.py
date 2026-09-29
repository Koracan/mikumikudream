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
| `env="MMDM_EXPLICIT_FILE_OVERRIDE"` 这类显式**文件**覆盖设了却不存在 | **红** |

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
⇒ **清场当场变红**，看到的人会以为清场弄坏了东西。判「现场**本身**在不在」才对，而「现场在不在」
只有一份实现（`tests/ground_truth.py`）—— 本文件不再自己写一份祖先链（见下面的静态守卫）。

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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ground_truth as gt  # noqa: E402  —— 真值现场定位的**唯一**实现

# 本套件真正会读的真值文件（相对现场根）。**新增用例读了新文件就加到这里**：
# 这份登记表是「本机有现场却少了文件」的唯一入口，漏登记就等于那条用例退回"自己 skip"。
REQUIRED_TRUTH_FILES = (
    # ★ 票 51 删掉的五条（**不是漏登记**）★
    #   ("tok.vmd") / ("tok-baked-hutao.vmd") / ("hutao","hutao.pmx") / ("_recon","hutao.json") /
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

def site_marker(anchor=None):
    """「本机有真值现场这回事」的标记 —— 判的是**真值现场本身**，不是「祖先里有个 `.dsh`」。

    返回：解析到的现场根（现场在时）；`$MMDM_GROUND_DIR` 给出的那个路径（**不管它在不在** ——
    显式指定是「环境坏了」那一档，必须红，不许在这里退化成 skip）；None = 现场整体不在本机、
    也没人显式指定 ⇒ 干净克隆，这条守卫合法地跳过。

    ★ 票 49 改的（旧标记是个坑）★ 旧标记问的是「祖先链上有没有一个 `.dsh` 目录」。那问错了：
    `.dsh/` 下面还住着 miku / Qt / vendor，**清场删 `.dsh/ground` 而留下 `.dsh/` 是常态**，
    旧标记于是把「现场整体不在本机」误判成「现场在却缺文件」⇒ 常态清场把这条守卫打红。

    ★ 这里走那份**唯一实现**（`gt.site()`），不自己再写一份祖先链 ★：定位只有一份实现
    （AGENTS.md 与下面那条静态守卫都钉着），而且候选表还会扩（例如加「主检出的 `.dsh/`」）——
    自己写一份副本迟早与它分叉。代价写明：定位器若坏到解析不出真值现场，这条守卫会跟着 skip ——
    但它**不再是无声的**：那种坏法会让所有 `gt.require` 用例一起响亮跳过，`[SKIP-CENSUS]` 逐条打印
    全部候选（skip 基线 0 条，见 docs/agents/test-disciplines.md ②）。
    """
    anchor = gt.REPO_ROOT if anchor is None else anchor
    override = os.environ.get(gt.GROUND_DIR_ENV)
    if override:
        # 显式指定**就是**「有现场这回事」：它在不在由 require() 判（不在 ⇒ GroundTruthBroken ⇒ 红）。
        return os.path.abspath(override)
    resolved = gt.site(anchor)
    return resolved.root if resolved.found else None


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
            # （_recon/hutao.json 是第三方派生数据，按政策移除）⇒ 用**仍然登记在册**的嵌套文件，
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
