#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 47：`<git-common-dir>/../.dsh/` 是**所有第三方资源的第一优先自动寻址位置**。

四类第三方资源（`.dsh/{tda,vendor,qt,ground}/**`）的寻址**只有一份实现**：`tools/dsh_root.py`。
本文件钉住三件事（每条都有**会失败的路径**，见下面每个类的 docstring）：

  1. ★ **主钉** ★ 工作树在**仓库外**时，四个定位器**都**命中**主检出**的 `.dsh/<子路径>`，
     而且它们消息里的候选表**第一自动项**就是它（顺序：① 显式覆盖 > ② 主检出 > ③ anchor > ④ 祖先链）；
  2. ★ **反证** ★ 把"主检出"那一步**拿掉**（测试里不让它出现）⇒ 主钉那几条**必须**失效
     （四个定位器回落到 anchor 那一份）—— 证明 1 是真判据，不是"本来就谁也找不到"；
  3. **鲁棒性与契约**：`git rev-parse` 给**相对路径** / `.git` 是**文件** / **没有 git / 不是仓库**
     ⇒ 那条候选**不存在**（不抛）；每一类资源的**红/skip 判定不变**（只改候选表与顺序）；
     显式覆盖**仍高于**主检出（显式意图优先）。

测试缝（**不必真建工作树**）：`dsh_root.main_checkout()` 是可传参的纯函数（`runner=` 注入 git 调用），
另外认一个**仅供测试**的 `$MMDM_DSH_ROOT=<目录>`（只替换②那一步，不是资源覆盖、不参与红/skip 判定）。
真世界证明（在仓库外的真工作树里跑一遍）记在票面 Comments。
"""
import contextlib
import os
import shutil
import subprocess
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

import dsh_root          # noqa: E402 —— 被测的**唯一**寻址实现
import ground_truth as gt  # noqa: E402 —— 真值现场 / miku（红）的定位器
import vendor_refs       # noqa: E402 —— 参考源（响亮 skip）的定位器
import verify_qt         # noqa: E402 —— Qt（响亮 skip）的定位器

#: `.dsh/` 下的四类资源（与 dsh_root.SUBS 同一批）。
QT_SUB = ("qt", verify_qt.QT_VERSION, verify_qt.QT_DIR_NAME)
RESOURCES = (
    ("tda", ("tda", "miku.pmx")),
    ("vendor", ("vendor",)),
    ("qt", QT_SUB),
    ("ground", ("ground",)),
)
#: 五个"显式覆盖"变量：走**自动候选**那条路的用例必须把它们全清掉。
ALL_OVERRIDES = ("MMDM_TDA_MIKU", "MMDM_TDA_DIR", "MMDM_VENDOR_DIR", "MMDM_QT_ROOT",
                 "MMDM_GROUND_DIR")


# ---------------------------------------------------------------- 小工具

@contextlib.contextmanager
def env(**values):
    """临时改环境变量（None = 删掉它），无论成败都还原。"""
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


@contextlib.contextmanager
def auto_env(main_root):
    """走**自动候选**那条路：五个资源覆盖全清掉 + 注入主检出（②那一步）。"""
    values = {name: None for name in ALL_OVERRIDES}
    values[dsh_root.MAIN_ROOT_ENV] = main_root
    with env(**values):
        yield


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)


def first_automatic(cands):
    """候选表里**第一条不是显式覆盖**的候选：`(标签, 路径)`。

    显式覆盖那条约定的标签以 `$` 开头（"$MMDM_VENDOR_DIR（显式指定）"）—— 自动候选里没有这种标签。
    """
    for label, path in cands:
        if not label.startswith("$"):
            return label, path
    raise AssertionError("候选表里一条自动候选都没有：%r" % (cands,))


def build_tree(base):
    """造两棵树：`<base>/main`（主检出）与 `<base>/wt`（仓库外的工作树），两边放**同一批**资源。

    两边都放是**有意的**：「主检出优先」这条只有在**两边都在**时才是可失败的判据 ——
    只放主检出那份，测试会因为"谁也找不到"而红，那就分不清是顺序错了还是文件没了。
    """
    main = os.path.join(base, "main")
    wt = os.path.join(base, "wt")
    for root in (main, wt):
        write(os.path.join(root, ".dsh", "tda", "miku.pmx"), b"fake pmx\n")
        os.makedirs(os.path.join(root, ".dsh", "vendor", "nanoem"), exist_ok=True)
        os.makedirs(os.path.join(root, ".dsh", *QT_SUB, "bin"), exist_ok=True)
        write(os.path.join(root, ".dsh", "ground", "sample.vmd"), b"fake vmd\n")
    return main, wt


def fake_git(stdout="", rc=0, stderr="", raises=None):
    """一个假的 git 调用（替代 subprocess.run）：用来测"git 那一步"的每一种形态。"""
    def runner(command, **kwargs):
        if raises is not None:
            raise raises
        return subprocess.CompletedProcess(command, rc, stdout=stdout, stderr=stderr)
    return runner


# ---------------------------------------------------------------- 1. 主钉：工作树在仓库外

class WorktreeOutsideTheRepositoryTest(unittest.TestCase):
    """★ 主钉 ★ 四个定位器都命中**主检出**的 `.dsh/<子路径>`（工作树在仓库外）。

    会失败的路径：见 `TheMainCheckoutStepIsLoadBearingTest`（把②那一步拿掉 ⇒ 这几条全红），
    以及票面的手工反证（把 `dsh_root.candidates()` 里插②那两行注掉，本类的用例必须红）。
    """

    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="t47-dsh-root-")
        cls.main, cls.wt = build_tree(cls.base)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_ground_and_miku_resolve_to_the_main_checkout(self):
        """真值现场（skip 那类）与 miku（红那类）都先命中主检出。"""
        with auto_env(self.main):
            self.assertEqual(gt.require("sample.vmd", anchor=self.wt),
                             os.path.join(self.main, ".dsh", "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(self.main, ".dsh", "tda", "miku.pmx"))
            self.assertTrue(gt.site(self.wt).found)
            self.assertIn("主检出", gt.site(self.wt).candidates[0][0])

    def test_vendor_resolves_to_the_main_checkout(self):
        """参考源（响亮 skip 那类）：vendor 根解析到主检出，nanoem 就在它下面。"""
        with auto_env(self.main):
            resolved = vendor_refs.vendor_site(self.wt)
            self.assertEqual(resolved.root, os.path.join(self.main, ".dsh", "vendor"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(self.main, ".dsh", "vendor", "nanoem"))

    def test_qt_resolves_to_the_main_checkout(self):
        """Qt（工具链那类）：自动候选里第一个存在的就是主检出那份。"""
        with auto_env(self.main):
            auto, label = verify_qt.qt_root_auto(anchor=self.wt)
            self.assertEqual(auto, os.path.join(self.main, ".dsh", *QT_SUB))
            self.assertIn("主检出", label)
            self.assertEqual(first_automatic(verify_qt.qt_candidates(anchor=self.wt))[1],
                             os.path.join(self.main, ".dsh", *QT_SUB))

    def test_every_message_lists_the_main_checkout_as_the_first_automatic_candidate(self):
        """★ 消息面 ★ 四份诊断里，候选表的第一自动项都是主检出，而且**排在 anchor 之前**。"""
        with auto_env(self.main):
            described = [
                ("tda", gt._describe_miku_candidates(self.wt)),
                ("vendor", vendor_refs.vendor_site(self.wt).describe()),
                ("qt", dsh_root.render(verify_qt.qt_candidates(anchor=self.wt))),
                ("ground", gt.site(self.wt).describe()),
            ]
            by_name = dict(RESOURCES)
            for name, text in described:
                main_path = os.path.join(self.main, ".dsh", *by_name[name])
                anchor_path = os.path.join(self.wt, ".dsh", *by_name[name])
                self.assertIn(main_path, text, "%s 的消息里没有主检出那条候选：%s" % (name, text))
                self.assertIn(anchor_path, text, "%s 的消息里没有 anchor 那条候选：%s" % (name, text))
                self.assertLess(text.index(main_path), text.index(anchor_path),
                                "%s 的消息里主检出必须排在 anchor 前面：%s" % (name, text))
            # 候选表本身（不是文本位置）：第一自动项就是它
            for name, parts in RESOURCES:
                cands = dsh_root.candidates(parts, anchor=self.wt)
                label, path = first_automatic(cands)
                self.assertEqual(path, os.path.join(self.main, ".dsh", *parts),
                                 "%s 的第一自动候选必须是主检出" % name)
                self.assertIn("主检出", label)

    def test_the_explicit_override_still_beats_the_main_checkout_candidate(self):
        """★ 顺序的另一半 ★ 显式覆盖（①）仍高于主检出（②）—— 显式意图优先，**不回落到自动候选**。"""
        explicit = os.path.join(self.base, "explicit")
        write(os.path.join(explicit, "tda", "miku.pmx"), b"explicit pmx\n")
        os.makedirs(os.path.join(explicit, "vendor", "nanoem"), exist_ok=True)
        os.makedirs(os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                 verify_qt.QT_DIR_NAME, "bin"), exist_ok=True)
        write(os.path.join(explicit, "ground", "sample.vmd"), b"explicit vmd\n")
        values = {
            dsh_root.MAIN_ROOT_ENV: self.main,
            "MMDM_TDA_DIR": os.path.join(explicit, "tda"),
            "MMDM_VENDOR_DIR": os.path.join(explicit, "vendor"),
            "MMDM_QT_ROOT": os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                         verify_qt.QT_DIR_NAME),
            "MMDM_GROUND_DIR": os.path.join(explicit, "ground"),
        }
        with env(**values):
            self.assertEqual(gt.require("sample.vmd", anchor=self.wt),
                             os.path.join(explicit, "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(explicit, "tda", "miku.pmx"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(explicit, "vendor", "nanoem"))
            self.assertEqual(verify_qt.qt_root_auto(anchor=self.wt)[0],
                             os.path.join(explicit, "qt", verify_qt.QT_VERSION,
                                          verify_qt.QT_DIR_NAME))
            # 显式覆盖那条**排在候选表第一位**，而且它的标签以 $ 开头（= first_automatic 会跳过它）
            self.assertTrue(gt.site(self.wt).candidates[0][0].startswith("$"))
            self.assertTrue(vendor_refs.vendor_site(self.wt).candidates[0][0].startswith("$"))
            self.assertTrue(verify_qt.qt_candidates(anchor=self.wt)[0][0].startswith("$"))

    def test_a_missing_explicit_override_is_still_red_and_never_falls_back_to_main(self):
        """★ 契约不许变 ★ 显式指定却不在 ⇒ 红（miku）/ 红（vendor）的判定不变，**不**偷偷用主检出那份。"""
        with env(**{dsh_root.MAIN_ROOT_ENV: self.main,
                    "MMDM_TDA_DIR": os.path.join(self.base, "no-such-tda")}):
            with self.assertRaises(gt.RequiredAssetMissing):
                gt.require_miku(anchor=self.wt)
        with env(**{dsh_root.MAIN_ROOT_ENV: self.main,
                    "MMDM_VENDOR_DIR": os.path.join(self.base, "no-such-vendor")}):
            with self.assertRaises(vendor_refs.VendorRefBroken):
                vendor_refs.require("nanoem", anchor=self.wt)


# ---------------------------------------------------------------- 2. 反证：主检出那一步是**承重**的

class TheMainCheckoutStepIsLoadBearingTest(unittest.TestCase):
    """★ 反证 ★ 把②那一步拿掉（测试里不让它出现）⇒ 上面那些"命中主检出"的断言**必须**失效。

    这是"主钉不是空转"的机器版本：拿掉之后四个定位器只能回落到 anchor 那一份，
    而消息里会实话实说"主检出那条候选不可用（原因）"。
    """

    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="t47-counterproof-")
        cls.main, cls.wt = build_tree(cls.base)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_without_the_main_checkout_candidate_every_locator_falls_back_to_the_anchor(self):
        with auto_env(self.main), mock.patch.object(
                dsh_root, "main_checkout",
                return_value=(None, "反证：主检出那一步被拿掉")):
            # 反证生效的前提：候选表里**没有**②那条（否则这条反证没意义）
            cands = dsh_root.candidates(("ground",), anchor=self.wt)
            self.assertTrue(all("主检出" not in label for label, _path in cands), cands)
            self.assertEqual(gt.require("sample.vmd", anchor=self.wt),
                             os.path.join(self.wt, ".dsh", "ground", "sample.vmd"))
            self.assertEqual(gt.require_miku(anchor=self.wt),
                             os.path.join(self.wt, ".dsh", "tda", "miku.pmx"))
            self.assertEqual(vendor_refs.require("nanoem", anchor=self.wt),
                             os.path.join(self.wt, ".dsh", "vendor", "nanoem"))
            self.assertEqual(verify_qt.qt_root_auto(anchor=self.wt)[0],
                             os.path.join(self.wt, ".dsh", *QT_SUB))
            # 而且消息必须说得出"为什么没有那一条"（候选表少一条就要解释）
            self.assertIn("主检出那条候选不可用", gt.site(self.wt).describe())
            self.assertIn("主检出那条候选不可用", vendor_refs.vendor_site(self.wt).describe())
            self.assertIn("主检出那条候选不可用",
                          dsh_root.render(verify_qt.qt_candidates(anchor=self.wt))
                          + dsh_root.main_note(dsh_root.main_checkout(self.wt)[1]))
            self.assertNotEqual(gt.require("sample.vmd", anchor=self.wt),
                                os.path.join(self.main, ".dsh", "ground", "sample.vmd"))


# ---------------------------------------------------------------- 3. git 那一步的形态（纯函数 + 注入 runner）

class TheGitStepIsRobustTest(unittest.TestCase):
    """`git rev-parse --git-common-dir` 的每一种形态：相对路径 / 绝对路径 / 不是仓库 / 没有 git。

    全部走 `git_main_checkout(anchor, runner=...)` 的**纯函数**接口 —— 不必真的建工作树。
    """

    def setUp(self):
        self.anchor = tempfile.mkdtemp(prefix="t47-git-")
        self.addCleanup(shutil.rmtree, self.anchor, ignore_errors=True)

    def test_a_relative_git_common_dir_is_resolved_against_the_anchor(self):
        """★ 相对路径是常态 ★ 在仓库根跑 git，`--git-common-dir` 就是 `.git`（相对那次 cwd）。"""
        runner = fake_git("%s\n.git\n" % self.anchor)
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertEqual(main, self.anchor, why)
        self.assertIsNone(why)

    def test_an_absolute_git_common_dir_of_a_linked_worktree_gives_the_main_checkout(self):
        """worktree 的常态：主检出的 `.git` 是**绝对路径**（那里的 `.git` 是目录）。"""
        main = os.path.join(self.anchor, "main")
        os.makedirs(os.path.join(main, ".git"))
        runner = fake_git("%s\n%s\n" % (self.anchor, os.path.join(main, ".git").replace("\\", "/")))
        resolved, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertEqual(resolved, main, why)

    def test_not_a_git_repository_gives_no_candidate_and_a_reason(self):
        """不是仓库（含没有 git 的机器）⇒ 那条候选**不存在**，理由如实记录，**不抛**。"""
        runner = fake_git("", rc=128, stderr="fatal: not a git repository (or any of the parent "
                                            "directories): .git")
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("rc=128", why)
        self.assertIn("not a git repository", why)

    def test_git_that_cannot_run_gives_no_candidate_and_a_reason(self):
        runner = fake_git(raises=OSError("git 不在 PATH 上"))
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("跑不动 git", why)

    def test_an_anchor_that_is_not_the_top_of_its_git_tree_is_skipped(self):
        """anchor 只是仓库里的某个子目录 ⇒ ②那一步跳过（否则会把"候选全空"悄悄变成"命中主树"）。"""
        top = os.path.join(self.anchor, "repo")
        os.makedirs(os.path.join(top, "sub"))
        runner = fake_git("%s\n%s\n" % (top, os.path.join(top, ".git")))
        main, why = dsh_root.git_main_checkout(os.path.join(top, "sub"), runner=runner)
        self.assertIsNone(main)
        self.assertIn("顶层", why)

    def test_a_common_dir_that_is_not_named_dot_git_is_not_guessed(self):
        """子模块那种 `<super>/.git/modules/<name>` ⇒ 认不出主检出，如实说"拿不到"（不猜一棵树）。"""
        runner = fake_git("%s\n%s\n" % (self.anchor,
                                        os.path.join(self.anchor, "super", ".git", "modules", "x")))
        main, why = dsh_root.git_main_checkout(self.anchor, runner=runner)
        self.assertIsNone(main)
        self.assertIn("--git-common-dir", why)

    def test_unexpected_output_is_not_guessed(self):
        main, why = dsh_root.git_main_checkout(self.anchor, runner=fake_git("only one line\n"))
        self.assertIsNone(main)
        self.assertIn("两行", why)

    def test_a_missing_main_candidate_leaves_the_candidate_list_and_a_note(self):
        """没有②那条时：候选表里就没有它，而且有一句话说明为什么（不为空、不报错）。"""
        with env(**{dsh_root.MAIN_ROOT_ENV: None}), mock.patch.object(
                dsh_root, "main_checkout", return_value=(None, "反证：没有 git")):
            cands = dsh_root.candidates(("vendor",), anchor=self.anchor)
            self.assertTrue(all("主检出" not in label for label, _path in cands), cands)
            self.assertTrue(cands[0][0].startswith("<anchor>"), cands)
            self.assertIn("主检出那条候选不可用（反证：没有 git）",
                          dsh_root.main_note(dsh_root.main_checkout(self.anchor)[1]))
            self.assertNotIn("主检出", dsh_root.render(cands))

    def test_every_candidate_is_an_absolute_path_and_exists_checked(self):
        """候选一律**绝对路径**且逐条过存在性检查（不许盲信）；存在的那条才会被选中。"""
        with auto_env(self.anchor):
            cands = dsh_root.candidates(("tda", "miku.pmx"), anchor=self.anchor)
            for _label, path in cands:
                self.assertTrue(os.path.isabs(path), path)
            self.assertEqual(dsh_root.render(cands).count("(不存在)"), len(cands))
            # 要的是**文件**：存在性判据必须由调用方给（默认是目录）—— 不许盲信。
            self.assertIsNone(dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor))
            write(os.path.join(self.anchor, ".dsh", "tda", "miku.pmx"), b"x\n")
            self.assertEqual(
                dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor,
                                  exists=os.path.isfile),
                os.path.join(self.anchor, ".dsh", "tda", "miku.pmx"))
            self.assertIsNone(
                dsh_root.dsh_root(("tda", "miku.pmx"), anchor=self.anchor),
                "默认存在性判据是目录 ⇒ miku.pmx 是文件，不算命中")

    def test_the_ancestor_chain_length_is_unchanged(self):
        """④ 祖先链的级数上限不变（6 级）：`lookups=0` 时只剩 ①/②/③ 三条。"""
        with auto_env(self.anchor):
            self.assertEqual(len(dsh_root.candidates(("ground",), anchor=self.anchor, lookups=0)),
                             2)                      # ② 主检出 + ③ anchor
            self.assertEqual(len(dsh_root.candidates(("ground",), anchor=self.anchor)),
                             2 + dsh_root.ANCESTOR_LOOKUPS)
            self.assertEqual(dsh_root.ANCESTOR_LOOKUPS, 6)


# ---------------------------------------------------------------- 4. 真布局（本机这棵树）

class TheRealLayoutPutsTheMainCheckoutFirstTest(unittest.TestCase):
    """真布局（不注入任何东西）：**本机这棵树**的第一自动候选也是主检出。

    在**仓库外的真工作树**里跑本模块时，这条就是"真世界证明"的机器版本（anchor = 那棵工作树）——
    它必须在那里也绿，否则"工作树在仓库外"那个坑还在。
    """

    def test_the_main_checkout_of_this_tree_resolves(self):
        main, why = dsh_root.main_checkout(ROOT)
        self.assertIsNotNone(main, "本机这棵树必须解析出主检出（%s）" % why)
        self.assertTrue(os.path.isdir(os.path.join(main, ".git")),
                        "主检出根的 .git 必须是**目录**（worktree 里它是文件，主检出里是目录）：%s"
                        % main)

    def test_the_first_automatic_candidate_is_that_main_checkout(self):
        main, why = dsh_root.main_checkout(ROOT)
        if main is None:                       # pragma: no cover - 上一轮已经断言过
            self.fail("拿不到主检出：%s" % why)
        for name, parts in RESOURCES:
            label, path = first_automatic(dsh_root.candidates(parts, anchor=ROOT))
            self.assertEqual(path, os.path.join(main, ".dsh", *parts), name)
            self.assertIn("主检出", label)


# ---------------------------------------------------------------- 5. 顺序写进文档了

class TheAddressingOrderIsWrittenDownTest(unittest.TestCase):
    """文档即契约：`docs/agents/dsh-layout.md` 的「寻址顺序」一节必须把四条顺序与四个子路径写下来。"""

    def read(self, *parts):
        with open(os.path.join(ROOT, *parts), "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()

    def test_the_layout_doc_has_the_addressing_section(self):
        doc = self.read("docs", "agents", "dsh-layout.md")
        self.assertIn("寻址顺序", doc)
        self.assertIn("tools/dsh_root.py", doc, "必须点名唯一实现")
        for name in ("MMDM_TDA_MIKU", "MMDM_TDA_DIR", "MMDM_VENDOR_DIR", "MMDM_QT_ROOT",
                     "MMDM_GROUND_DIR"):
            self.assertIn("$" + name, doc, "①那一条里必须点名 %s" % name)
        for parts in (("tda",), ("vendor",), ("qt",), ("ground",)):
            self.assertIn("/.dsh/" + parts[0], doc)
        # 顺序：主检出那一条**写在** anchor 那一条前面（文档里第一次出现的位置就是顺序表）
        self.assertLess(doc.index("<主检出>"), doc.index("<anchor>"),
                        "「寻址顺序」那一节必须把②主检出写在③anchor 前面")
        self.assertIn("第一自动候选", doc)

    def test_the_doc_says_why_the_main_checkout_comes_first(self):
        doc = self.read("docs", "agents", "dsh-layout.md")
        for needle in ("仓库外", "只有主检出那一份"):
            self.assertIn(needle, doc, "要写清「为什么主检出优先」：%r" % needle)

    def test_the_doc_says_the_override_still_wins(self):
        doc = self.read("docs", "agents", "dsh-layout.md")
        self.assertIn("覆盖仍高于自动候选", doc,
                      "要写清「显式覆盖仍高于主检出」—— 显式意图优先（票 47 的读法）")


if __name__ == "__main__":
    unittest.main(verbosity=2)
