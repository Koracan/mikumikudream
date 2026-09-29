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
| `env="MMDM_HUTAO"` 这类显式**文件**覆盖设了却不存在 | **红** |

## 2. 元级反证：把真值目录改名/挪走 ⇒ 相关用例必须红

我们**不动** `<repo>/.dsh/ground`（别的 worktree 正在并行用真值），而是用
`$MMDM_GROUND_DIR` 指到一个空目录 —— 对定位代码来说，「目录被改名了」与「显式指到一个空现场」
是同一件事（都会走到"现场解析到了、文件不在"这条红路径）。人工反证跑法（报告里贴了原始输出）：

    MMDM_GROUND_DIR=<空目录>  <py> tests/run_all.py --pattern "test_io_vmd_curve_semantics.py"   # ⇒ 红
    MMDM_GROUND_DIR=<真值根>  <py> tests/run_all.py --pattern "test_io_vmd_curve_semantics.py"   # ⇒ 绿

## 3. 本机有真值现场 ⇒ 本套件要用的每一份真值文件都必须真的在

★ 2026-09-29（票 48）**改的标记** ★：「本机有现场」的标记是**真值现场本身**（`<p>/.dsh/ground` 目录）
存在，或 `$MMDM_GROUND_DIR` 被**显式给出**；旧标记是「祖先链上有一个 `.dsh` 目录」—— 那判的是
"本机是开发机"，不是"本机有真值"：清场时最自然的状态是"删 `.dsh/ground` 但留 `.dsh/`"
（miku / Qt / vendor 还在），而旧标记在那时**仍然成立** ⇒ 这条用例会在**没有真值现场**的机器上报
「本机有 `.dsh` 却解析不到真值现场」= 一条**假红**。
标记成立时：解析必须命中，且 REQUIRED_TRUTH_FILES 里每一份文件都必须存在 —— 少一个就是**红**，
不是那条用例自己 skip（那正是本票要堵的坑）。★ 两条会失败的路径都在 `RequiredTruthFilesTest` 里 ★：
「`.dsh/` 在而 `.dsh/ground` 不在 ⇒ 标记必须**消失**（= 干净克隆那一档）」与
「`$MMDM_GROUND_DIR=<空目录>` ⇒ 仍然**红**（那是"环境坏了"档，不许降级成 skip）」。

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
    ("tok.vmd",),                                              # test_io_vmd_curve_semantics / test_18 / test_03_motion
    ("tok-baked-hutao.vmd",),                                   # test_03_motion / test_07_export_abc
    ("hutao", "hutao.pmx"),                                     # test_03/05/06/07/08/18 / test_c3c5
    ("_recon", "hutao.json"),                                   # test_03_inspect（独立解析器的 oracle）
    ("oracle", "oracle.jsonl"),                                 # test_18（真实逐帧 oracle）
    ("collect2", "cam-authored.vmd"),                           # test_24（真实 MMD 的相机块）/
                                                                #   test_04c_camera（相机段往返 + 采样解析解）
    ("collect2", "cam-authored-2.vmd"),                         # test_24 /
                                                                #   test_04c_camera（右端点曲线 + 相机段往返）
    ("collect2", "ikon-nocam", "ikon-nocam.vmd"),               # test_fixture_channel_discipline
    ("collect2", "ikoff-nocam", "ikoff-nocam.vmd"),             # test_fixture_channel_discipline
    # ★ 票 48 从这份登记表里删掉的两条（**不是漏登记**）★
    #   ("collect","append-translate","out","oracle.jsonl") 与 ("collect","sdef-skin","out","oracle.vertices.jsonl")：
    #   这两份采集**已经入库**成 assets/oracle/{append-translate,sdef-skin}/，而 test_c3 / test_14 改读库内字节
    #   ⇒ 它们不再是「本机有现场却少了文件」的入口（现场被清掉也不该因此红）。**不许**因为"现场还在"加回来。
)

# 真值现场的**位置**（标记自己重复这三段字面量；理由见 site_marker 的 docstring）。
SITE_MARKER_RELPARTS = (".dsh", "ground")


def site_marker(anchor=gt.REPO_ROOT):
    """「本机存在真值现场」的标记：**真值现场本身**在不在（或 `$MMDM_GROUND_DIR` 是否显式给出）。

    ★ 2026-09-29（票 48）改的 ★：旧标记是"祖先链上有一个 `.dsh` 目录"（返回那个 `.dsh` 的路径）。
    那判的是「本机是开发机」，不是「本机有真值」—— 清场时最自然的状态是**删 `.dsh/ground` 而留下
    `.dsh/`**（miku / Qt / vendor 还在），旧标记在那时仍然成立 ⇒ 这条用例会在**没有真值现场**的机器上
    报"本机有 `.dsh` 却解析不到真值现场"= 一条**假红**。现在按用途判：

      * `$MMDM_GROUND_DIR` **显式给出** ⇒ 直接返回它，**不论它在不在**：显式指定却不在是"环境坏了"
        （`ground_truth.require` 抛 `GroundTruthBroken` ⇒ 红），**不许**在这里降级成 skip；
      * 否则从 anchor 起按祖先链看一眼 `<p>/.dsh/ground` **真的在不在**；不在 ⇒ `None`（= 干净克隆那一档，
        调用方 skip）。

    返回 `(标签, 路径)` 或 `None`。
    ★ 这里**故意不调用** ground_truth.site()：标记必须独立于被测的解析逻辑。否则解析一被改坏，
    标记也跟着消失 ⇒ 守卫自己也静默 skip ⇒ 又成了「看起来绿」。所以这里只重复**位置**
    （`SITE_MARKER_RELPARTS` 这三段字面量），存在性判断自己做 —— 于是"现场在而解析坏了"照旧会红
    （`require` 抛 `GroundTruthUnavailable` 时，调用方把它报成问题）。
    """
    override = os.environ.get(gt.GROUND_DIR_ENV)
    if override:
        return ("$%s（显式指定）" % gt.GROUND_DIR_ENV, os.path.abspath(override))
    directory = os.path.abspath(anchor)
    for _ in range(gt.ANCESTOR_LOOKUPS + 1):
        candidate = os.path.join(directory, *SITE_MARKER_RELPARTS)
        if os.path.isdir(candidate):
            return ("祖先 %s 下的 .dsh/ground" % directory, candidate)
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
    return None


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
                gt.require("tok.vmd")
            text = str(caught.exception)
        self.assertIn(gt.GROUND_DIR_ENV, text)
        self.assertIn("找过的候选", text)

    def test_an_empty_ground_dir_is_red_not_a_silent_skip(self):
        """★ 元级反证 ★：$MMDM_GROUND_DIR=<空目录>（= 真值目录被改名/搬走的等价效果）⇒ **红**。"""
        with tempfile.TemporaryDirectory() as empty:
            with env(gt.GROUND_DIR_ENV, empty):
                for relative in (("tok.vmd",), ("collect2", "cam-authored.vmd")):
                    with self.assertRaises(gt.GroundTruthBroken) as caught:
                        gt.require(*relative)
                    self.assertIn("但这次要用的文件不在", str(caught.exception))

    def test_pointing_at_the_real_site_is_green(self):
        resolved = gt.site(gt.REPO_ROOT)
        if not resolved.found:
            self.skipTest("真值现场整体不在本机。" + resolved.describe())
        with env(gt.GROUND_DIR_ENV, resolved.root):
            self.assertTrue(os.path.isfile(gt.require("tok.vmd")))
            self.assertTrue(os.path.isfile(gt.require("collect2", "cam-authored.vmd")))

    def test_a_missing_site_skips_and_prints_every_candidate(self):
        """干净克隆：跳过，但理由里必须有**它找过的所有候选路径**。"""
        with tempfile.TemporaryDirectory() as lonely:
            with env(gt.GROUND_DIR_ENV, None), env("MMDM_HUTAO", None):
                with self.assertRaises(gt.GroundTruthUnavailable) as caught:
                    gt.require("tok.vmd", anchor=lonely)
                text = str(caught.exception)
        self.assertIn("找过的候选", text)
        for _label, path in gt.candidates(lonely):
            self.assertIn(path, text, "skip 理由里少了候选路径：%s" % path)

    def test_an_explicit_file_override_that_is_missing_is_red(self):
        with env("MMDM_HUTAO", os.path.join(gt.REPO_ROOT, "build", "no-such-model.pmx")):
            with self.assertRaises(gt.GroundTruthBroken) as caught:
                gt.require("hutao", "hutao.pmx", env="MMDM_HUTAO")
            self.assertIn("MMDM_HUTAO", str(caught.exception))


class RequiredTruthFilesTest(unittest.TestCase):
    """本机有真值现场 ⇒ 本套件要用的每一份真值文件都必须真的在（少一个 = 红，不是 skip）。"""

    def test_every_required_truth_file_exists_when_the_site_marker_is_present(self):
        marker = site_marker()
        if marker is None:
            self.skipTest("真值现场**本身**不在本机（祖先链上没有 .dsh/ground，也没有 $%s）⇒ 干净克隆 / "
                          "已清场。%s" % (gt.GROUND_DIR_ENV, gt.site(gt.REPO_ROOT).describe()))
        problems = []
        for relative in REQUIRED_TRUTH_FILES:
            try:
                gt.require(*relative)
            except gt.GroundTruthUnavailable as exc:
                problems.append("本机有真值现场（%s）却解析不到：%s" % (marker[1], exc))
            except gt.GroundTruthBroken as exc:
                problems.append(str(exc))
        self.assertEqual(problems, [], "本机有真值现场（%s），但这些真值文件不在（补齐它们，或删掉用例里"
                                       "对它的依赖）：\n  " % marker[1] + "\n  ".join(problems))

    def test_the_marker_is_the_site_itself_not_the_dot_dsh_directory(self):
        """★ 反证（这正是票 48 要修的那个坑）★：`.dsh/` **在**而 `.dsh/ground` **不在** ⇒ 标记必须**消失**。

        旧标记（祖先链上有 `.dsh`）在这里返回真值 ⇒ 清场后的机器（`.dsh/` 还在，miku/Qt/vendor 还在）
        会报一条**假红**"本机有 .dsh 却解析不到真值现场"。新标记判的是**现场本身**。
        另一半：`$MMDM_GROUND_DIR` 显式给出时标记**照样成立**（红由 require 判 —— 不许降级成 skip）。
        """
        with tempfile.TemporaryDirectory() as tmp:
            only_dsh = os.path.join(tmp, ".dsh")
            os.makedirs(only_dsh)
            with env(gt.GROUND_DIR_ENV, None):
                self.assertIsNone(site_marker(anchor=tmp),
                                  "`.dsh/` 在而 `.dsh/ground` 不在 ⇒ 标记必须消失（= 干净克隆那一档）")
                os.makedirs(os.path.join(only_dsh, "ground"))
                marker = site_marker(anchor=tmp)
                self.assertIsNotNone(marker, "`.dsh/ground` 一在，标记就必须回来")
                self.assertEqual(os.path.normcase(marker[1]),
                                 os.path.normcase(os.path.join(only_dsh, "ground")))
            with env(gt.GROUND_DIR_ENV, os.path.join(tmp, "no-such-site")):
                explicit = site_marker(anchor=tmp)
                self.assertIsNotNone(explicit, "$MMDM_GROUND_DIR 显式给出 ⇒ 标记成立（红由 require 判）")
                self.assertIn(gt.GROUND_DIR_ENV, explicit[0])
                with self.assertRaises(gt.GroundTruthBroken):
                    gt.require("tok.vmd", anchor=tmp)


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
