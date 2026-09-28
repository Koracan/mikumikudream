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

「本机有现场」的标记是 `<repo>/.dsh` 目录存在（那是本机工作区，不是版本库内容）。
标记成立时：解析必须命中，且 REQUIRED_TRUTH_FILES 里每一份文件都必须存在 —— 少一个就是**红**，
不是那条用例自己 skip（那正是本票要堵的坑）。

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
    ("collect", "append-translate", "out", "oracle.jsonl"),     # test_c3_append_translate
    ("collect", "sdef-skin", "out", "oracle.vertices.jsonl"),   # test_14
)

def site_marker():
    """「本机存在真值现场」的标记：祖先链上有一个 `.dsh` 目录（本机工作区，不是版本库内容）。

    ★ 这里**故意不调用** ground_truth.site()：标记必须独立于被测的解析逻辑。否则解析一被改坏，
    标记也跟着消失 ⇒ 守卫自己也静默 skip ⇒ 又成了「看起来绿」。
    """
    directory = gt.REPO_ROOT
    for _ in range(gt.ANCESTOR_LOOKUPS + 1):
        candidate = os.path.join(directory, ".dsh")
        if os.path.isdir(candidate):
            return candidate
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
            self.skipTest("祖先链上没有 .dsh 目录 ⇒ 真值现场整体不在本机（干净克隆）。%s"
                          % gt.site(gt.REPO_ROOT).describe())
        problems = []
        for relative in REQUIRED_TRUTH_FILES:
            try:
                gt.require(*relative)
            except gt.GroundTruthUnavailable as exc:
                problems.append("本机有 %s 却解析不到真值现场：%s" % (marker, exc))
            except gt.GroundTruthBroken as exc:
                problems.append(str(exc))
        self.assertEqual(problems, [], "本机有真值现场，但这些真值文件不在（补齐它们，或删掉用例里"
                                       "对它的依赖）：\n  " + "\n  ".join(problems))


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
