#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`.dsh/<子路径>` 定位的**唯一**实现 —— 六类第三方资源（tda / vendor / qt / ground / lamb / embed）的寻址顺序只写在这里。

## 这是什么

第三方资源**不能入库**（模型/动作的分发条件 / 体积 / 许可），只能放在 `.dsh/` 下（各机器一份）。五类消费者各要一份：

  | 子路径 | 谁在要 | 缺了怎么办 |
  |---|---|---|
  | `.dsh/tda/miku.pmx` | 需要完整人物模型的用例（`tests/ground_truth.py` 的 `require_miku`） | **红** + 下载入口（**不许** skip） |
  | `.dsh/lamb/lamb-long.vmd` | 需要标准动作的用例（`tests/ground_truth.py` 的 `require_lamb`） | **红** + 下载入口与密码指引（**不许** skip） |
  | `.dsh/vendor/**` | `tools/vendor_refs.py` 的契约表（三个 vendor 校验脚本 + saba harness） | **响亮 skip** + 取回命令 |
  | `.dsh/qt/<版本>/<arch>` | GUI 目标（`tools/verify_qt.py` / `MMDM_QT_ROOT`） | **响亮 skip** + `mise run fetch_qt` |
  | `.dsh/ground/**` | 采集现场（缓冲，入库后清掉）。**没有定位器消费者**：`tests/test_02_dsh_root.py` 拿它当示例子路径判候选顺序，`tests/test_58_real_mmd_attribution.py` 的那一条直连 `.dsh/ground/collect/<样本>/out` | 无所谓（没有契约判它红 / skip） |
  | `.dsh/embed/**` | 便携打包要的官方 embeddable CPython 归档（`tools/python_embed.py`） | **响亮 skip** + `mise run fetch_python_embed` |

（票 50 加的 lamb 那一行就在上面；它与 tda 同档 —— **缺 ⇒ 红**。）

**本文件只回答一个问题：这份资源的候选在哪、按什么顺序找**。缺了是红还是 skip **不在这里判** ——
那由各定位器自己的契约决定（tda / lamb 的 `RequiredAssetMissing`、`VendorRefBroken`/
`VendorRefUnavailable`、GUI 的 AssertionError/SkipTest）。所以：本文件对"没有"只给结论与理由，**从不抛**。

## 寻址顺序（写死的契约；`docs/agents/dsh-layout.md` 的「寻址顺序」一节是同一份）

  ① **显式覆盖**（最高，且**权威**）：`$MMDM_TDA_MIKU`（文件级）> `$MMDM_TDA_DIR`（目录级）/
     `$MMDM_VENDOR_DIR` / `$MMDM_QT_ROOT` / `$MMDM_GROUND_DIR` / `$MMDM_LAMB_DIR`（lamb 也有**文件级**的
     `$MMDM_LAMB_FILE`，与 miku 同一形状，写在 `tests/ground_truth.py`）。显式指定**不回落到任何自动候选**
     （"我明明指了 X，它却偷偷用了 Y" 是最难查的一类假绿）。
  ② **主检出的 `.dsh/<子路径>`**（**第一自动候选**）= `<git-common-dir>/..` + `/.dsh/<子路径>` 
  ③ `<anchor>/.dsh/<子路径>`（anchor = 本测试树的仓库根/工作树根）
  ④ 祖先链：从 anchor 往上逐级找 `<p>/.dsh/<子路径>`（最多 `ANCESTOR_LOOKUPS` 级）

**为什么主检出的排在 anchor 前面**：工作树可能在**仓库外**（历史里真发生过：
`git worktree add --detach ../verify-t05`、`git worktree add .dsh/t05b-verify`）。那种布局下
anchor 及其祖先链**都碰不到**主检出，于是"寻址不到"会伪装成"资源没有"——而真正的原因是
"你还没下载这份资源"。第三方资源**全机只有主检出那一份**，所以它必须**第一眼**被命中。

覆盖仍高于主检出 ：显式意图（`$MMDM_VENDOR_DIR` 等）永远优先；主检出只是**第一自动**候选。

## 鲁棒性（这几条都是实测踩过的）

  * `git rev-parse --git-common-dir` **可能给相对路径**（相对那次 git 的 cwd；在仓库根跑就是 `.git`）
    ⇒ 一律按 anchor 解析成绝对路径，不假设它是绝对的；
  * worktree 的 `.git` 是**文件**（不是目录）—— 那是 git 自己的事，我们只读 `--git-common-dir`；
  * **没有 git / 不是仓库 / git 超时** ⇒ 主检出那条候选**不存在**（不是抛异常）；
  * 主检出那条候选只在 **anchor 就是它所在 git 树的顶层**（`--show-toplevel` == anchor）时才算 ——
    anchor 只是仓库里的某个子目录时，"主检出"不是这棵树的主人，硬猜会**悄悄**把
    "候选全空"变成"命中主树"，于是"红/skip 的理由"就变成谎话（`tests/test_29_*` 的
    `test_no_override_and_no_model_turns_red_with_url_and_every_candidate` 正是这条反证）；
  * 每一条候选**都要真的过存在性检查**（默认 `os.path.isdir`；Qt 要 `<根>/bin`，bullet 要文件 ——
    由调用方传 `exists=`）—— 不许盲信。

## 测试缝（不必真建工作树）

  * `main_checkout()` / `git_main_checkout()` 是**可传参的纯函数**（`runner=` 注入 git 调用）；
  * 仅供测试 `$MMDM_DSH_ROOT=<目录>` 直接注入"主检出根"，替代那一趟 git。
    它**只**替换主检出那一步，不是资源覆盖（资源覆盖仍是 ① 的那几个变量），也**不**参与红/skip 判定。

跑法（自证：把每个资源的结论与**全部候选**直接打出来）：

    <python> tools/dsh_root.py [--anchor <目录>] [--sub tda|vendor|qt|ground|lamb]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
#: 本实现所在树的根（= 本测试树的仓库根 / 工作树根）。**只当 anchor 的默认值** ——
#: 它不是"资源在哪"的答案，答案由候选顺序决定。
REPO_ROOT = os.path.dirname(HERE)

#: `.dsh/` 下的五类资源（子路径的第一段）。
SUB_TDA = "tda"
SUB_VENDOR = "vendor"
SUB_QT = "qt"
SUB_GROUND = "ground"
#: 票 50：标准动作 lamb（`.dsh/lamb/lamb-long.vmd`）—— 与 tda 同档（缺 ⇒ 红），只是消费者不同。
SUB_LAMB = "lamb"
#: 便携打包票 02：官方 embeddable CPython 归档（`.dsh/embed/python-3.XX.Y-embed-amd64.zip`）——
#: 与 vendor / qt 同档（工具链那半：缺 ⇒ **响亮 skip**），消费者是打包脚本 tools/python_embed.py。
SUB_EMBED = "embed"
SUBS = (SUB_TDA, SUB_VENDOR, SUB_QT, SUB_GROUND, SUB_LAMB, SUB_EMBED)

#: 每类资源的**显式覆盖**环境变量（**目录级**；miku 另有文件级的 `$MMDM_TDA_MIKU`、lamb 另有
#: 文件级的 `$MMDM_LAMB_FILE` —— 两个文件级变量都在 `tests/ground_truth.py` 里）。
#: 显式覆盖**永远高于任何自动候选**（顺序 ①），且**指定了就不回落到自动候选**。
OVERRIDE_ENVS = {
    SUB_TDA: "MMDM_TDA_DIR",
    SUB_VENDOR: "MMDM_VENDOR_DIR",
    SUB_QT: "MMDM_QT_ROOT",
    SUB_GROUND: "MMDM_GROUND_DIR",
    SUB_LAMB: "MMDM_LAMB_DIR",
    # 文件级的 $MMDM_PYTHON_EMBED_ZIP（指向归档**文件**本身）在 tools/python_embed.py 里，
    # 与 $MMDM_TDA_MIKU / $MMDM_LAMB_FILE 同一形状。
    SUB_EMBED: "MMDM_EMBED_DIR",
}

#: 仅供测试 直接注入"主检出根"（替代 `git rev-parse --git-common-dir` 那一步）。
#: 有了它就不必真的建一棵工作树来测"工作树在仓库外"。它不是资源覆盖。
MAIN_ROOT_ENV = "MMDM_DSH_ROOT"

#: 从 anchor 往上找几级（与四个定位器原来的上限**一致**：6 级够覆盖 `<repo>/.dsh/wt/<name>` 与更深的布局，
#: 又不会一路走到盘根去找一个别人的 `.dsh/`）。
ANCESTOR_LOOKUPS = 6
GIT_TIMEOUT = 60


# ==================================== 候选（顺序就是契约） ====================================

def sub_parts(sub):
    """子路径 -> 元组：`vendor` / `("qt", "6.11.2", "msvc2022_64")` / `qt/6.11.2/msvc2022_64` 都认。"""
    if isinstance(sub, (list, tuple)):
        parts = tuple(str(part) for part in sub)
    else:
        parts = tuple(part for part in str(sub).replace("\\", "/").split("/") if part)
    if not parts:
        raise ValueError("empty sub-path (what is wanted is a relative path under .dsh/, for example vendor or "
                         "('qt', '6.11.2', 'msvc2022_64'))")
    return parts


def sub_rel(sub):
    """标签里写的人话形态：`qt/6.11.2/msvc2022_64`。"""
    return "/".join(sub_parts(sub))


def override_candidate(sub, override=None):
    """① 显式覆盖那条候选：`(标签, 绝对路径)`；没有就是 None。

    `override` 给了就用它（调用方可能有文件级覆盖，例如 `$MMDM_TDA_MIKU` -> miku.pmx 本身），
    没给就按 `OVERRIDE_ENVS` 读环境变量。空串 = 没设（与 `os.environ.get` 的语义一致）。
    """
    if override is not None:
        return tuple(override)
    key = sub_parts(sub)[0]
    name = OVERRIDE_ENVS.get(key)
    if not name:
        return None
    value = os.environ.get(name)
    if not value:
        return None
    return ("$%s (given explicitly)" % name, os.path.abspath(value))


def main_label(sub):
    return "<main checkout>/.dsh/%s (<git-common-dir>/..; first automatic candidate)" % sub_rel(sub)


def main_candidate(sub, main_root):
    """② 主检出那条候选（`<main>/.dsh/<子路径>`）；`main_root` 拿不到时返回 None。"""
    if not main_root:
        return None
    return (main_label(sub), os.path.join(main_root, ".dsh", *sub_parts(sub)))


def anchor_label(sub, anchor):
    return "<anchor>/.dsh/%s (anchor=%s)" % (sub_rel(sub), anchor)


def ancestor_label(sub, directory):
    return "an ancestor %s, .dsh/%s" % (directory, sub_rel(sub))


def candidates(sub, anchor=REPO_ROOT, override=None, lookups=None, runner=None, main=None):
    """找过的**全部**候选，`(标签, 绝对路径)`，顺序 = 查找顺序（① 覆盖 -> ② 主检出 -> ③ anchor -> ④ 祖先）。

    每一条都在这里，一条都不许藏 ：skip / 红的话里必须能逐条打出来，否则"跳过"就等于
    没人看见那个死掉的检查（`docs/agents/test-disciplines.md` 第 2 条）。

    主检出那条**拿不到时不出现在候选表里**（候选表里只有**可以真的去检查存在性**的路径）；
    为什么拿不到写在 `main_checkout()` 的 why 里，由 `main_note()` 贴到消息里。
    """
    parts = sub_parts(sub)
    anchor = os.path.abspath(anchor)
    if main is None:
        main = main_checkout(anchor, runner=runner)
    found = []
    entry = override_candidate(sub, override)
    if entry is not None:
        found.append(entry)
    entry = main_candidate(sub, main[0])
    if entry is not None:
        found.append(entry)
    found.append((anchor_label(sub, anchor), os.path.join(anchor, ".dsh", *parts)))
    limit = ANCESTOR_LOOKUPS if lookups is None else lookups
    directory = anchor
    for _ in range(limit):
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
        found.append((ancestor_label(sub, directory), os.path.join(directory, ".dsh", *parts)))
    return found


def render(cands, exists=None):
    """候选表 -> 一行人话（标签 -> 路径(存在/不存在)）；red / skip 的消息都用它。"""
    check = exists or os.path.isdir
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if check(path) else "(missing)")
                     for label, path in cands)


# ==================================== 主检出（`<git-common-dir>/..`） ====================================

def _text(value):
    """git 的输出可能是 bytes（PIPE）也可能是 str（测试替身）—— 统一成 str。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def _first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def git_main_checkout(anchor=REPO_ROOT, runner=None):
    """跑 git 拿主检出根：`(根 或 None, 为什么拿不到 或 None)`。

    判据（全部实测过）：
      * `--show-toplevel` 必须 == anchor（anchor 是它自己那棵 git 树的顶层）—— 否则主检出那一步跳过；
      * `--git-common-dir` 可能是**相对路径**（相对那次 git 的 cwd = anchor）⇒ 解析成绝对；
      * `--git-common-dir` 的 basename 必须是 `.git`（worktree 时它指向**主检出**的 `.git`；
        `.git` 是文件还是目录与这里无关，git 自己认）；子模块那种 `<super>/.git/modules/<name>`
        ⇒ 认不出主检出，如实说"拿不到"（宁可不给候选，也不猜错一棵树）；
      * 没有 git / 不是仓库 / 超时 ⇒ `(None, 原因)`，**不抛**。
    """
    run = runner or subprocess.run
    anchor = os.path.abspath(anchor)
    command = ["git", "rev-parse", "--show-toplevel", "--git-common-dir"]
    try:
        proc = run(command, cwd=anchor, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "cannot run git (%s)" % exc
    out = _text(getattr(proc, "stdout", ""))
    err = _text(getattr(proc, "stderr", ""))
    rc = getattr(proc, "returncode", None)
    if rc != 0:
        return None, ("git rev-parse --show-toplevel --git-common-dir rc=%s (%s)"
                      % (rc, _first_line(err) or _first_line(out) or "no output"))
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    if len(lines) < 2:
        return None, "git did not print two lines (--show-toplevel / --git-common-dir): %r" % out
    toplevel, common = lines[0], lines[1]
    if not os.path.isabs(toplevel):
        toplevel = os.path.join(anchor, toplevel)
    toplevel = os.path.normpath(toplevel)
    if os.path.normcase(toplevel) != os.path.normcase(anchor):
        return None, ("the anchor is not the top of its own git tree (--show-toplevel=%s) => the main-checkout step is skipped"
                      % toplevel)
    if not os.path.isabs(common):
        # 相对路径是常态（在仓库根跑就是 `.git`）：git 给的是**相对那次 cwd（= anchor）**的路径。
        common = os.path.join(anchor, common)
    common = os.path.normpath(common)
    if os.path.basename(common).lower() != ".git":
        return None, "the --git-common-dir git gave is not <main checkout>/.git (%r)" % lines[1]
    return os.path.dirname(common), None


def main_checkout(anchor=REPO_ROOT, runner=None):
    """主检出根：`(根 或 None, 为什么拿不到 或 None)`。

    仅供测试的注入 `$MMDM_DSH_ROOT` 直接给答案（不走 git）—— 这样"工作树在仓库外"不必真的建工作树。
    """
    injected = os.environ.get(MAIN_ROOT_ENV)
    if injected:
        return os.path.abspath(injected), None
    return git_main_checkout(anchor, runner=runner)


def main_note(why):
    """主检出那条候选**没进候选表**时的一句话（进了就是 ""）。诊断里必须看得见"为什么不找它"。"""
    if why is None:
        return ""
    return "; the main-checkout candidate is unavailable (%s)" % why


# ==================================== 解析（存在性检查；不抛） ====================================

class DshSite(object):
    """一次解析的结果：解析到的根（没有就是 None）+ **找过的全部候选** + 主检出那一步的结论。"""

    __slots__ = ("sub", "root", "candidates", "override", "main_root", "main_why")

    def __init__(self, sub, root, cands, override=None, main_root=None, main_why=None):
        self.sub = sub                    # `.dsh/` 下的第一段（tda / vendor / qt / ground）
        self.root = root                  # 解析到的绝对路径；没有就是 None
        self.candidates = list(cands)     # [(标签, 路径), ...]，顺序 = 查找顺序
        self.override = override          # 非 None = 有人显式指定过（**权威**：不回落到候选）
        self.main_root = main_root        # 主检出根（拿不到就是 None）
        self.main_why = main_why          # 主检出那一步为什么拿不到

    @property
    def found(self):
        return self.root is not None

    def render(self, exists=None):
        return render(self.candidates, exists)

    def main_note(self):
        return main_note(self.main_why)


def site(sub, anchor=REPO_ROOT, override=None, exists=None, lookups=None, runner=None):
    """解析一个资源：`DshSite`。**不抛** —— 缺了是红还是 skip 由调用方的契约决定。

    显式覆盖是权威 ：`override`（或对应的环境变量）一旦给了，就只看它那一条 ——
    它不在就是"环境坏了"（由调用方判红），**绝不**回落到自动候选。
    """
    parts = sub_parts(sub)
    anchor = os.path.abspath(anchor)
    entry = override_candidate(sub, override)
    main_root, main_why = main_checkout(anchor, runner=runner)
    cands = candidates(sub, anchor, override=override, lookups=lookups, runner=runner,
                       main=(main_root, main_why))
    check = exists or os.path.isdir
    if entry is not None:
        path = entry[1]
        return DshSite(parts[0], path if check(path) else None, cands, override=path,
                       main_root=main_root, main_why=main_why)
    for _label, path in cands:
        if check(path):
            return DshSite(parts[0], path, cands, main_root=main_root, main_why=main_why)
    return DshSite(parts[0], None, cands, main_root=main_root, main_why=main_why)


def dsh_root(sub, anchor=REPO_ROOT, **kwargs):
    """解析到的绝对路径（没有就是 None）。**不抛** —— 红/skip 的判定在四个定位器里。"""
    return site(sub, anchor=anchor, **kwargs).root


# ==================================== 自证（把候选与结论直接打出来） ====================================

def status(anchor=REPO_ROOT, only=None):
    anchor = os.path.abspath(anchor)
    print("[INFO] anchor = %s" % anchor)
    print("[INFO] lookup order: 1) explicit override (%s) 2) the main checkout .dsh/<sub-path> (<git-common-dir>/..; first automatic candidate)"
          "3) <anchor>/.dsh/<sub-path> 4) the ancestor chain (at most %d levels)"
          % (" / ".join("$" + name for name in OVERRIDE_ENVS.values()), ANCESTOR_LOOKUPS))
    root, why = main_checkout(anchor)
    print("[INFO] main checkout = %s%s" % (root or "(unavailable)", "" if why is None else " (%s)" % why))
    if os.environ.get(MAIN_ROOT_ENV):
        print("[INFO] $%s=%s (a **test-only** injection: the main-checkout step skips git)"
              % (MAIN_ROOT_ENV, os.environ[MAIN_ROOT_ENV]))
    for sub in ([only] if only else SUBS):
        parts = sub_parts(sub)
        resolved = site(parts, anchor=anchor)
        print("[%s] %-8s %s" % ("OK" if resolved.found else "SKIP", sub_rel(parts),
                                resolved.root or "not found"))
        print("       candidates searched (in lookup order): %s%s" % (resolved.render(), resolved.main_note()))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="the only implementation of .dsh/<sub-path> location (prints the candidates and the verdict)")
    parser.add_argument("--anchor", default=REPO_ROOT, help="which tree to start the search from (default: the root of the tree this implementation lives in)")
    parser.add_argument("--sub", default=None, help="look at one kind of resource only: %s" % " / ".join(SUBS))
    args = parser.parse_args(argv)
    if args.sub and args.sub not in SUBS:
        print("usage: %s [--anchor <dir>] [--sub %s]" % (os.path.basename(__file__), "|".join(SUBS)),
              file=sys.stderr)
        return 2
    return status(args.anchor, args.sub)


if __name__ == "__main__":
    sys.exit(main())
