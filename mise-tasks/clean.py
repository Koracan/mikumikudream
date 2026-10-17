#!/usr/bin/env python
#MISE description="清理 .dsh/ 与 build/ 下的临时文件（白名单之外全删；默认只打印计划，--apply 才真的删）"
"""清理两个被 gitignore 的现场（`.dsh/`、`build/`）：**白名单之外全删**。

## 为什么是白名单，而不是"删我认识的那些垃圾"

一次会话会在 `.dsh/` 与 `build/` 里留下几十个探针脚本、日志、中间 jsonl 与半成品目录（累计几 GB）。
按"认识的垃圾"删，下一次总会有新名字漏网；所以这里按**白名单**判：路径只有**在表里**才留下，
别的一律删。代价是表写错就会删掉不该删的 —— 所以每条都带理由，表就是这份实现里最要紧的东西
（`DSH_RESOURCE_REASONS` / `DSH_EXTRA_REASONS` / `BUILD_KEEP_DIRS` / `BUILD_KEEP_FILES` /
`BUILD_KEEP_SUFFIXES`）。加一条比删一条容易，误删一条要重新下载几百 MB，甚至不可再生。

* `.dsh/` 那六个资源子路径的**名单来自 `tools/dsh_root.py` 的 SUBS**（`.dsh/<子路径>` 的六类资源
  只有那一份实现），本文件只补"为什么不能删"；
* `build/` 的规则分三类：CMake/ninja 自己的名字（删了 = 从零 configure + 全量重编译）、构建产物
  （陈旧守卫判的就是 `build/*.exe` 旧没旧）、以及技术栈产物（`dist` 便携包、`portable-build` 那一份
  便携构建树、`screenshots`、`test-results`、`bench-results`、`config`/`projects`/`cache` 三个
  开发版自己的数据根
  —— 其中 `build/projects/` 里是**手工存过的工程文件**，删了不可再生）。

## 两条安全闸

1. **默认只打印计划**：`--apply` 才真的删。这条入口永远不"顺手"删东西。
2. **有人在整跑就拒绝**：`build/test-tmp/run-all.lock` 被一个活 pid 拿着 ⇒ rc=2，什么都不动
   （那份整跑正在用 `build/test-tmp/<module>/` 里的东西）。判据是唯一实现 `tests/run_all_lock.py`；
   拿不到它 ⇒ rc=4，宁可不判也不猜。

范围只有**这个仓库**：`<repo>/.dsh`、`<repo>/build`，以及仓库里的 `$MMDM_BUILD_DIR` /
`$MMDM_PACK_EXE_DIR`。白名单语义对着仓库外的目录跑就等于删别人的东西，所以那两个变量指到仓库外时
只报一行、一根手指都不动它。

## 多出来的那一节：这一棵树自己的**旧孤儿窗口**

一整跑被中断（Ctrl-C / 被杀 / 崩）之后，它起过的窗口还活着，而父进程全死了 —— 那个窗口**按住**
`<tree>/build/mmdm_gui.exe`，下一次 `mise run build` 于是以 LNK1104 失败（构建会点名是谁按着，
但按着的那一个仍然得有人收）。所以这条入口顺带把**这一棵树自己的**那些收掉，并**逐条点名**
（pid + 命令行）：

* 形状三条缺一不可：命令行里那颗可执行文件的**路径**（abspath 比，**不按映像名**）落在这一棵树的
  build/ 目录里、命令行**恰好**是 `--port 0`、父进程已经不在（父号不在进程表里，或者那个号已被
  回收 ⇒ 真正的父进程早走了）；
* 默认（只打计划）同样把它逐条印出来，让人先看见再决定；`--apply` 才按**身份**收（号 + 它自己
  句柄上读到的创建时间，`tools/process_identity.py`）—— 别的树的、父进程还活着的、带项目文件或
  具名端口的、判不出来的一律不碰；
* 判形状与收那两个动作都住在 `tools/build_dir_orphans.py`（这一层只把它请过来、把它的报告原样
  转印）。整跑在跑时这条入口照旧拒绝一切（rc=2），窗口那一步也一个都不动。

## 用法

    mise run clean                     # 计划（dry run）：留了什么、要删什么、各占多大
    mise run clean --apply             # 真的删
    mise run clean --keep build/mine   # 额外保留（glob，相对仓库根；可重复）
    mise run clean --apply --purge build/dist/stage
                                       # 连白名单里的这一条也删（故意的，所以要点名）

退出码：0 计划 / 删完（含"没什么可删"）；1 参数被点名拒绝（不认识的 token、--keep/--purge 缺值、
同一条路径既 --keep 又 --purge、--purge 的模式一个都没命中）；2 有整跑正持着锁；3 删除时有点名的
路径失败（其余照删）；4 判不了"有没有整跑在跑"（`tests/run_all_lock.py` 拿不到）；
5 有孤儿窗口被点名却**没收掉**（其余照收；删除也成功时给这个码）。
"""
import fnmatch
import os
import shutil
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import dsh_root  # noqa: E402 —— `.dsh/<子路径>` 的六类资源只有这一份名单（下面的表照它长）

DSH_DIRNAME = ".dsh"
BUILD_DIRNAME = "build"

ENV_BUILD_DIR = "MMDM_BUILD_DIR"
ENV_PACK_DIR = "MMDM_PACK_EXE_DIR"
#: 与 mise.toml 的 `MMDM_PACK_EXE_DIR` 默认值、mise-tasks/test.py 的 `DEFAULT_PACK_EXE_DIR` 同一份。
#: 只有在不经过 mise（判据直接起本脚本）时才用得上它。
DEFAULT_PACK_DIR = os.path.join(BUILD_DIRNAME, "portable-build")

EXIT_OK = 0
EXIT_BAD_ARGUMENTS = 1
EXIT_WHOLE_RUN = 2
EXIT_DELETE_FAILED = 3
EXIT_NO_LOCK_JUDGE = 4
EXIT_WINDOWS_LEFT = 5

#: 收这一棵树自己的孤儿窗口那一层（判形状 + 按身份收；只读的那一半在 tools/ 里）。
ORPHAN_TOOL = os.path.join(ROOT, "tools", "build_dir_orphans.py")

USAGE = """usage: mise run clean [--apply] [--keep GLOB]... [--purge GLOB]...
  no argument            print the plan (dry run): what stays, what would be deleted, how big
  --apply                really delete (this entry never deletes without it); it also collects this
                         tree's own orphan windows (see "orphan windows" below)
  --keep GLOB            keep one more path (glob against the repo-relative path, "build/mine";
                         repeatable; a directory that matches is kept whole)
  --purge GLOB           delete even a whitelisted path ("build/dist/stage"); repeatable
  -h | --help | /?       this text

whitelist (everything else under <repo>/.dsh and <repo>/build is deleted):
  .dsh/{tda,lamb,vendor,qt,embed,ground}                (the list comes from tools/dsh_root.py)
  .dsh/{wt,skills} .dsh/tmp/bow.vmd
  build/{CMakeCache.txt,build.ninja,rules.ninja,cmake_install.cmake,CPackConfig.cmake,
         CPackSourceConfig.cmake,compile_commands.json,.ninja_deps,.ninja_log}
  build/{CMakeFiles,.qt,src,third_party,_deps,i18n,config,projects,cache,dist,screenshots,
         test-results,bench-results} and the portable build tree ($MMDM_PACK_EXE_DIR)
  the build's own products at the root of each build tree: *.exe *.dll *.pdb *.lib *.exp *.ilk
  (the layout rules only look at the root of a build tree: a scene directory holding a copy of a
  build/ tree is deleted whole instead of being half kept)

orphan windows of this tree (printed in both modes; collected only with --apply):
  a process whose program is a file under one of this tree's build directories, whose command line
  is exactly "<that program> --port 0", and whose parent is gone -- the windows a whole run started
  and an interrupted run left behind, still holding <tree>/build/mmdm_gui.exe open (LNK1104). They
  are collected one by one by identity (pid + the creation time read on their own handle), never by
  image name; another tree's windows, windows with a live parent, and windows started on a project
  file or a named port are left alone. Each one is printed as a [ORPHAN] line (pid + command line).
"""


# ==================================== 白名单：`.dsh/` ====================================

#: `.dsh/` 下**整棵保留**的六类资源 -> 为什么不能删。键就是 dsh_root 的那六个子路径常量，
#: 所以"哪六类"这件事不在这里抄第二遍（tests/test_tools_mise_clean.py 双向判这张表与 SUBS 一致）。
DSH_RESOURCE_REASONS = {
    dsh_root.SUB_TDA:
        "the policy asset <repo>/.dsh/tda/miku.pmx: cases that need the full character go RED without"
        " it, and it cannot be committed (redistribution terms) -- the download link is in"
        " tests/ground_truth.py",
    dsh_root.SUB_LAMB:
        "the policy asset <repo>/.dsh/lamb/lamb-long.vmd: same class as tda (RED when missing; the"
        " password of the archive is in the video description)",
    dsh_root.SUB_VENDOR:
        "the third-party reference sources + the saba oracle harness (~285 MB, ~15 minutes to fetch):"
        " one earlier cleanup deleted this and turned three verifiers into permanently red scripts --"
        " `mise run fetch_vendor_refs` fetches it back",
    dsh_root.SUB_QT:
        "the pinned Qt 6.11.2 / win64_msvc2022_64 install (~320 MB, ~15 minutes): `mise run fetch_qt`"
        " fetches it back, and without it every GUI target is loudly skipped",
    dsh_root.SUB_EMBED:
        "the pinned embeddable CPython archive (~12 MB): `mise run fetch_python_embed` fetches it back,"
        " and packaging reads it",
    dsh_root.SUB_GROUND:
        "the collection scene (class (c) buffer): no criterion reads it, but it is the raw material of"
        " the ingests and cannot be rebuilt from the repo -- ingest it, then `--purge` it",
}

#: `.dsh/` 下另外几条（不在 dsh_root 的六类里，但删了会疼）-> 理由。
DSH_EXTRA_REASONS = {
    "wt":
        "the parallel worktrees live here (<repo>/.dsh/wt/<name>): deleting one throws away that tree's"
        " checkout and leaves stale git worktree bookkeeping behind",
    "skills":
        "the per-checkout agent skills: re-installing them costs a fetch, and a live session may be"
        " reading them right now",
    "tmp/bow.vmd":
        "a one-off scene with **no download source** (.dsh/tmp/bow.vmd): test_76 / test_77 read it and"
        " ADR-0023 cites it, so it is not scratch -- the rest of .dsh/tmp/ is",
}

#: 显式覆盖（目录级那几个在 dsh_root.OVERRIDE_ENVS 里）指到**仓库里**时也算权威：用户指了它，
#: 那它就不许被清理删掉。文件级的三个是同一个形状，写在这里。
FILE_OVERRIDE_ENVS = ("MMDM_TDA_MIKU", "MMDM_LAMB_FILE", "MMDM_PYTHON_EMBED_ZIP")


# ==================================== 白名单：`build/` ====================================

#: CMake / ninja / 这份工程**自己的**目录名（任何一层）-> 理由。整棵保留。
BUILD_KEEP_DIRS = {
    "CMakeFiles":
        "CMake's own bookkeeping and the per-target object files (deleting it means a cold configure"
        " and a full rebuild)",
    ".qt":
        "the Qt deploy support files CMake writes at generate time",
    "src":
        "the per-target directories: CMakeFiles/ + cmake_install.cmake + that target's .lib",
    "third_party":
        "the built third-party dependencies (alembic / bullet / imath libs and their cmake configs)",
    "_deps":
        "where FetchContent lands (this configuration has none; kept so a future one is not deleted)",
    "i18n":
        "the UI text catalog the build deploys next to the exe (build/i18n/catalog.tsv)",
    "config":
        "one of the dev build's own data roots (it sits next to the exe): build/config/ holds the"
        " control-port preference and friends",
    "projects":
        "one of the dev build's own data roots: **projects saved by hand land here** -- not regenerable",
    "cache":
        "one of the dev build's own data roots: runtime caches next to the exe",
    "screenshots":
        "the product directory of `mise run gui_screenshot` (the default MMDM_SCREENSHOT_OUT)",
    "test-results":
        "the whole run's result files (the evidence channel of ADR-0020): tickets quote these exact"
        " paths, so deleting them is a deliberate act (`--purge build/test-results`)",
    "bench-results":
        "one bench run's readings (text + a machine readable twin, ADR-0037): a bench run leaves its premises"
        " and every item's reading here, and a report quotes the exact path, so deleting it is a"
        " deliberate act (`--purge build/bench-results`)",
    "dist":
        "the portable package's product directory (the zip + the staging tree; `mise run pack`)",
}

#: CMake / ninja 写的**文件**名（任何一层）-> 理由。整份保留。
BUILD_KEEP_FILES = {
    "CMakeCache.txt":
        "the configure cache (also the file the GUI-switch guard compares)",
    "build.ninja":
        "ninja's build graph",
    "rules.ninja":
        "the same, for the generator that writes one",
    "cmake_install.cmake":
        "CMake's install script (one at every level)",
    "CPackConfig.cmake":
        "CPack's configuration, written at generate time",
    "CPackSourceConfig.cmake":
        "the same, for the source package",
    "compile_commands.json":
        "the compilation database (kept whenever it exists)",
    ".ninja_deps":
        "the header dependencies (deleting it means the next build recompiles everything)",
    ".ninja_log":
        "ninja's build log: incremental builds and trustworthy relinks read it",
}

#: 构建树自己的形状只落在**它的根**那一层（CMake 的布局就在那儿：CMakeFiles/、src/、third_party/、
#: dist/、根上的 exe 与那份缓存）。所以下面这三张名字表只认**距构建根一层以内**的条目 —— 一个被
#: 误当成"构建树"的现场目录（例如某次判据复制的假 build/）因此整棵删得掉，而不是因为里面有个
#: mmdm.exe 就半棵留下。嵌套的构建根（build/portable-build）会把自己那一层重置成第 0 层。
#:
#: 构建产物的后缀 -> 理由。名字来自 CMake 的 target 布局（exe 落在构建根）。
BUILD_KEEP_SUFFIXES = {
    ".exe":
        "build products: mmdm.exe / mmdm_gui.exe and the per-target test exes (the stale guard judges"
        " exactly build/*.exe)",
    ".dll":
        "build products: the shipped python3*.dll and anything else the build links",
    ".pdb":
        "debug symbols of the objects above (a relink needs them to mean anything)",
    ".lib":
        "the static libraries of the targets (they live in src/<target>/ and third_party/)",
    ".exp":
        "linker export files that sit next to a .dll",
    ".ilk":
        "incremental link state",
}


# ==================================== 计划：走两棵树 ====================================

class Keep(object):
    """一条路径为什么留下。

    `walk`：要不要继续往里判。两种用法：**嵌套的构建根**（`build/portable-build` 自己是另一棵 CMake
    树，里面按同一张 build 表判 ⇒ `inherit=False`）与"被保留的目录里有人用 --purge 点了名"
    （⇒ `inherit=True`：子节点默认跟着保留，只有点到名的才删）。
    """

    __slots__ = ("reason", "walk", "inherit")

    def __init__(self, reason, walk=False, inherit=False):
        self.reason = reason
        self.walk = walk
        self.inherit = inherit


def match_any(rel, patterns):
    """rel 命中哪个模式（返回那个模式，没有就是 None）。模式是**相对某一棵树**的 posix 路径 glob。"""
    for pattern in patterns:
        if fnmatch.fnmatch(rel, pattern):
            return pattern
    return None


def rebase(value, prefix):
    """把仓库相对的路径 / 模式挪到某一棵树里：`build/dist/stage` + `build` -> `dist/stage`。

    不在那棵树里（或者就是那棵树本身）=> None：那一条与这棵树无关。
    """
    value = value.replace("\\", "/").strip("/")
    prefix = prefix.replace("\\", "/").strip("/")
    if value == prefix or not value.startswith(prefix + "/"):
        return None
    return value[len(prefix) + 1:]


def purge_inside(rel, purge):
    """有没有 purge 模式指着 rel **里面**：有的话，一个整棵保留的目录也得走进去。"""
    return any(pattern.startswith(rel + "/") for pattern in purge)


def entry_bytes(path):
    """这条路径占多少字节（目录递归；读不动的部分按 0 —— 大小只是给人看的，不参与判决）。"""
    try:
        if os.path.isfile(path) or os.path.islink(path):
            return os.path.getsize(path)
    except OSError:
        return 0
    total = 0
    for base, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def human(size):
    if size < 1024:
        return "%d B" % size
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024 or unit == "TB":
            return "%.1f %s" % (value, unit)
    return "%.1f TB" % value


def plan_tree(root, rule, purge):
    """走一棵树 -> (kept, deleted, unreadable)。

    * kept = [(树内相对路径, 理由)]；
    * deleted = [(树内相对路径, 字节)]：**整棵删得掉的目录只报它自己这一条**（里面的东西不再逐条报，
      字节也不重复计）；
    * unreadable = [(路径, 为什么读不动)]：读不动就当**保留**（看不见的东西不在任何一份计划里），
      并且它让祖先目录一起留下。

    `rule(rel, depth)` 里的 depth 从构建根算起（第 0 层 = 根自己）；走到一个"嵌套的构建根"时，
    它里面的那一层重新从 0 算 —— 否则 build/ 表会漏掉 portable-build/ 根上的那些名字。
    """
    def walk(path, rel, inherited, depth):
        purge_hit = match_any(rel, purge) if rel else None
        if purge_hit is not None:
            return [], [(rel, entry_bytes(path))], []
        decision = rule(rel, depth) if rel else None
        if rel and decision is None and inherited is not None:
            if not purge_inside(rel, purge):
                return [(rel, inherited)], [], []       # 继承保留：整棵留下，不往里走
            decision = Keep(inherited, walk=True, inherit=True)
        elif rel and decision is not None and not decision.walk and purge_inside(rel, purge):
            decision = Keep(decision.reason, walk=True, inherit=True)
        kept = [(rel, decision.reason)] if (rel and decision is not None) else []
        if decision is not None and not decision.walk:
            return kept, [], []
        if not os.path.isdir(path):
            if decision is None and rel:
                return [], [(rel, entry_bytes(path))], []
            return kept, [], []
        try:
            names = sorted(os.listdir(path))
        except OSError as exc:
            return kept, [], [(rel or root, str(exc))]
        inner = decision.reason if (decision is not None and decision.inherit) else None
        deleted, unreadable, survivors = [], [], False
        #   嵌套的构建根：它里面的那一层是这个新构建树的第 0 层
        inner_depth = 0 if (decision is not None and decision.walk and not decision.inherit) \
            else depth + 1
        for name in names:
            child = "%s/%s" % (rel, name) if rel else name
            child_kept, child_deleted, child_unreadable = walk(os.path.join(path, name), child, inner,
                                                              inner_depth)
            kept += child_kept
            deleted += child_deleted
            unreadable += child_unreadable
            if child_kept or child_unreadable:
                survivors = True
        if survivors or not rel:
            return kept, deleted, unreadable
        if decision is None:
            return kept, [(rel, entry_bytes(path))], unreadable
        return kept, deleted, unreadable

    if not os.path.isdir(root):
        return [], [], []
    return walk(root, "", None, 0)


# ==================================== 两棵树的白名单规则 ====================================

def dsh_rule(extra_keep, keep_patterns, purge):
    """`.dsh/` 的规则：六个资源子路径 + wt / skills / tmp/bow.vmd + 指到仓库里的显式覆盖 + --keep。"""
    table = {}
    for sub in dsh_root.SUBS:
        table[sub] = DSH_RESOURCE_REASONS[sub]
    table.update(DSH_EXTRA_REASONS)
    table.update(extra_keep)

    def rule(rel, _depth=0):
        hit = match_any(rel, keep_patterns)
        if hit is not None:
            return Keep("(--keep %s)" % hit)
        reason = table.get(rel)
        if reason is None:
            return None
        if purge_inside(rel, purge):
            return Keep(reason, walk=True, inherit=True)
        return Keep(reason)

    return rule


def build_rule(nested_roots, keep_patterns):
    """`build/` 的规则：构建树根那一层的布局 + 产物后缀 + 嵌套的构建根（那一份便携构建树）。"""

    def rule(rel, depth=0):
        hit = match_any(rel, keep_patterns)
        if hit is not None:
            return Keep("(--keep %s)" % hit)
        if rel in nested_roots:
            return Keep(nested_roots[rel], walk=True)
        if depth > 1:
            return None                      # 构建树的形状只在自己那一层（见 BUILD_KEEP_DIRS 上面的注释）
        name = rel.rsplit("/", 1)[-1]
        if name in BUILD_KEEP_DIRS:
            return Keep(BUILD_KEEP_DIRS[name])
        if name in BUILD_KEEP_FILES:
            return Keep(BUILD_KEEP_FILES[name])
        lowered = name.lower()
        for suffix in sorted(BUILD_KEEP_SUFFIXES):
            if lowered.endswith(suffix):
                return Keep(BUILD_KEEP_SUFFIXES[suffix])
        return None

    return rule


# ==================================== 整跑锁 ====================================

def lock_judge():
    """谁正拿着整跑锁 -> (rc, 判词行)。0 = 没人拿着（或者盘上根本没有锁），非 0 = 拒绝的判词。

    判据是唯一实现 `tests/run_all_lock.py`（锁文件的路径、活 pid 的判法都在那里）。拿不到它 ⇒ rc=4：
    这条入口要用它回答"我能不能动 build/test-tmp/"，答不出来就不动。
    """
    tests_dir = os.path.join(ROOT, "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    try:
        import run_all_lock
    except ImportError as exc:  # noqa: BLE001 —— import 侧的任何失败都是"判不了"
        return EXIT_NO_LOCK_JUDGE, [
            "cannot judge whether a whole run is in progress: the lock implementation is missing (%s)"
            % exc,
            "  looking for: %s" % os.path.join(tests_dir, "run_all_lock.py"),
            "  this entry refuses to delete what a whole run may be using (build/test-tmp/)"]
    lock = run_all_lock.RunLock()
    if not os.path.exists(lock.path):
        return EXIT_OK, []
    holder = lock.holder() or {}
    pid = holder.get("pid")
    if pid and run_all_lock.process_alive(pid):
        return EXIT_WHOLE_RUN, [
            "a whole run is in progress in this checkout: pid %s holds %s (since %s)"
            % (pid, lock.path, holder.get("started") or "an unknown time"),
            "  that run is sharing build/test-tmp/<module>/ with us, so nothing was touched",
            "  wait for pid %s, or delete %s by hand if that pid was recycled" % (pid, lock.path)]
    return EXIT_OK, []


# ==================================== 范围、参数、报告 ====================================

def path_in_repo(value):
    """环境变量给的那个路径 -> 仓库内的绝对路径；空 / 不在仓库里就是 None。"""
    if not value:
        return None
    absolute = os.path.abspath(value)
    try:
        if os.path.commonpath([absolute, ROOT]) != ROOT:
            return None
    except ValueError:                       # 不同盘符：commonpath 会抛
        return None
    return absolute


def is_inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


#: 一棵嵌套的构建树为什么单独成一条：`build/portable-build` 自己是另一棵 CMake 树（它有自己的
#: CMakeCache.txt 与 src/），所以目录要留、里面按同一张表判。谁嵌在谁里面由 roots() 算。
NESTED_TREE_REASON = ("another build tree (MMDM_BUILD_DIR / MMDM_PACK_EXE_DIR) is nested here: the"
                      " directory stays and its inside is judged by the same build table")


def roots(notes):
    """这次要清哪几棵树 -> [(树的名字, 绝对路径, 嵌套的构建树)]。仓库外的值只报一行。

    `<repo>/build` **永远**在表里：`$MMDM_BUILD_DIR` 指到别处时它照样是打包与整跑的落点
    （`build/dist`、`build/portable-build`、`build/test-tmp` 都硬编码在这儿），也照样是现场垃圾的家。
    嵌在另一棵树里的候选（默认那份便携构建树就嵌在 `build/` 里）**不单独走** —— 它由父树的
    "嵌套的构建根"那条规则判，否则同一条路径会被计划两次。
    """
    candidates = [os.path.join(ROOT, BUILD_DIRNAME)]
    for value in (os.environ.get(ENV_BUILD_DIR),):
        if path_in_repo(value) is not None:
            candidates.append(path_in_repo(value))
    pack_value = os.environ.get(ENV_PACK_DIR)
    pack = path_in_repo(pack_value) if pack_value else os.path.join(ROOT, DEFAULT_PACK_DIR)
    if pack is not None:
        candidates.append(pack)
    for name, value in ((ENV_BUILD_DIR, os.environ.get(ENV_BUILD_DIR)),
                        (ENV_PACK_DIR, pack_value)):
        if value and path_in_repo(value) is None:
            notes.append("%s=%s is outside this repo: left alone (this entry only walks %s)"
                         % (name, value, ROOT))
    unique, seen = [], set()
    for path in candidates:
        absolute = os.path.abspath(path)
        if absolute not in seen:
            seen.add(absolute)
            unique.append(absolute)
    trees = [(DSH_DIRNAME, os.path.join(ROOT, DSH_DIRNAME), {})]
    for path in unique:
        if any(path != other and is_inside(path, other) for other in unique):
            continue
        nested = {}
        for other in unique:
            if other != path and is_inside(other, path):
                nested[os.path.relpath(other, path).replace("\\", "/")] = NESTED_TREE_REASON
        trees.append((BUILD_DIRNAME, path, nested))
    return trees


def overrides_in_repo():
    """显式覆盖里指到**仓库内**的那些 -> {仓库相对路径（posix）: 理由}。目录级与文件级一视同仁。"""
    found = {}
    for name in list(dsh_root.OVERRIDE_ENVS.values()) + list(FILE_OVERRIDE_ENVS):
        path = path_in_repo(os.environ.get(name))
        if path is not None:
            found[os.path.relpath(path, ROOT).replace("\\", "/")] = \
                "$%s points here (an explicit override is authoritative)" % name
    return found


def parse_arguments(argv):
    """-> (kind, payload)：kind ∈ {help, refuse, run}；refuse 的 payload 是判词行。"""
    apply_delete = False
    keep, purge = [], []
    index = 0
    while index < len(argv):
        token = argv[index]
        lowered = token.lower()
        if lowered in ("-h", "--help", "/?"):
            return "help", None
        if lowered == "--apply":
            apply_delete = True
            index += 1
            continue
        if lowered in ("--keep", "--purge"):
            if index + 1 >= len(argv):
                return "refuse", ["%s takes a value: a path or glob relative to the repo root, e.g."
                                  " \"%s build/dist/stage\"" % (token, token)]
            (keep if lowered == "--keep" else purge).append(
                argv[index + 1].replace("\\", "/").strip("/"))
            index += 2
            continue
        if lowered.startswith(("--keep=", "--purge=")):
            return "refuse", ["%s: write the value as a separate token (\"--keep build/mine\")" % token]
        return "refuse", ["%r is not an argument of mise run clean" % token]
    for pattern in purge:
        if pattern in keep:
            return "refuse", ["%s is both --keep and --purge: that is a contradiction" % pattern]
    return "run", (apply_delete, keep, purge)


def remove_path(path):
    """删一条路径（文件或目录）。Windows 上一个只读文件就能让删除失败，所以清一次只读位再重试。"""
    if not os.path.isdir(path) or os.path.islink(path):
        try:
            os.remove(path)
            return
        except OSError as first:
            os.chmod(path, stat.S_IWRITE)
            try:
                os.remove(path)
            except OSError:
                raise first
        return
    try:
        shutil.rmtree(path)
        return
    except OSError as first:
        for base, dirs, names in os.walk(path):
            for name in list(names) + list(dirs):
                try:
                    os.chmod(os.path.join(base, name), stat.S_IWRITE)
                except OSError:
                    pass
        shutil.rmtree(path, ignore_errors=True)
        if os.path.exists(path):
            raise first


def apply_plan(deleted):
    """真的删 -> [(路径, 为什么)]（其余照删）。"""
    failures = []
    for rel, _size in deleted:
        try:
            remove_path(os.path.join(ROOT, rel.replace("/", os.sep)))
        except OSError as exc:
            failures.append((rel, str(exc)))
    return failures


def sweep_orphan_windows(build_trees, apply_delete):
    """这一棵树自己的**旧孤儿窗口** -> (要转印的报告行, 没收掉的个数, 一句"看不见")。

    判形状（程序在本树 build/ 下、命令行恰好 `--port 0`、父进程已经不在）与按身份收都在
    `tools/build_dir_orphans.py` 里：这一层只把它请过来、把它的报告（`[ORPHAN]` / `[WARN]`
    两个具名通道）原样转印 —— 于是"谁按着这份产物"（tools/build_dir_holders.py）与"哪几个是这一棵
    树自己的孤儿窗口"两件事不各写一遍，而收窗口这条路只有一处实现。

    工具不在 / 起不动 / 看不见进程表都**不是**这条入口的失败（它的主业是文件）：如实说一声，
    其余照做 —— 但"看不见"要被人看见（判词走第一个调用方的 `[WARN]`）。
    """
    if not os.path.isfile(ORPHAN_TOOL):
        return [], 0, ("the orphan window sweeper is not on this tree (%s), so this tree's windows were"
                       " left alone" % ORPHAN_TOOL)
    argv = [sys.executable, ORPHAN_TOOL]
    for path in build_trees:
        argv += ["--build-dir", path]
    if apply_delete:
        argv.append("--apply")
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return [], 0, "the orphan window sweeper could not be started (%s)" % exc
    lines = [line for line in ((proc.stdout or "") + (proc.stderr or "")).splitlines() if line.strip()]
    if proc.returncode == 1:
        return lines, 0, "this tree's orphan windows could not be looked for (the sweeper said so above)"
    return lines, 1 if proc.returncode == 3 else 0, None


def main(argv):
    kind, payload = parse_arguments(argv)
    if kind == "help":
        print(USAGE)
        return EXIT_OK
    if kind == "refuse":
        for line in payload:
            print("[FAIL] " + line, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return EXIT_BAD_ARGUMENTS
    apply_delete, keep_patterns, purge_patterns = payload

    rc, lines = lock_judge()
    if rc != EXIT_OK:
        for line in lines:
            print("[FAIL] " + line, file=sys.stderr)
        return rc

    notes = []
    trees = roots(notes)
    extra_keep = overrides_in_repo()
    print("[INFO] clean %s" % ROOT)
    print("[INFO] trees: %s" % ", ".join(path for _kind, path, _nested in trees))
    print("[INFO] the whitelist and its reasons are the tables in this file; everything else is deleted")

    #   这一棵树自己的孤儿窗口：**先收机器上的，再删盘上的**，而且默认只打计划（逐条 pid + 命令行，
    #   让人先看见再决定）。报告行由那个工具自己成形，这里只转印。
    build_trees = [path for kind, path, _nested in trees if kind == BUILD_DIRNAME]
    window_lines, windows_left, window_why = sweep_orphan_windows(build_trees, apply_delete)
    if window_why:
        print("[WARN] %s" % window_why)
    for line in window_lines:
        print(line)

    kept, deleted, unreadable = [], [], []
    for kind, path, nested in trees:
        prefix = os.path.relpath(path, ROOT).replace("\\", "/")
        if not os.path.isdir(path):
            notes.append("%s does not exist: nothing to do there" % path)
            continue
        keep_here = [rebased for rebased in (rebase(value, prefix) for value in keep_patterns)
                     if rebased]
        purge_here = [rebased for rebased in (rebase(value, prefix) for value in purge_patterns)
                      if rebased]
        if kind == DSH_DIRNAME:
            here_keep = {}
            for rel, reason in extra_keep.items():
                rebased = rebase(rel, prefix)
                if rebased:
                    here_keep[rebased] = reason
            rule = dsh_rule(here_keep, keep_here, purge_here)
        else:
            rule = build_rule(nested, keep_here)
        tree_kept, tree_deleted, tree_unreadable = plan_tree(path, rule, purge_here)
        kept.extend(("%s/%s" % (prefix, rel) if rel else prefix, reason) for rel, reason in tree_kept)
        deleted.extend(("%s/%s" % (prefix, rel) if rel else prefix, size) for rel, size in tree_deleted)
        unreadable.extend(tree_unreadable)

    for pattern in purge_patterns:
        if not any(fnmatch.fnmatch(rel, pattern) for rel, _size in deleted):
            print("[FAIL] --purge %s matched nothing: it is not on the whitelist and not on disk"
                  % pattern, file=sys.stderr)
            return EXIT_BAD_ARGUMENTS
    for pattern in keep_patterns:
        if not any(fnmatch.fnmatch(rel, pattern) for rel, _reason in kept + deleted):
            notes.append("--keep %s matched nothing on this tree" % pattern)

    for line in notes:
        print("[INFO] %s" % line)
    for rel, reason in kept:
        print("[KEEP] %s -- %s" % (rel, " ".join(reason.split())))
    for rel, size in deleted:
        print("[DEL ] %s (%s)" % (rel, human(size)))
    for rel, why in unreadable:
        print("[WARN] cannot read %s: %s (kept: what cannot be read is not deleted)" % (rel, why))

    kept_bytes = sum(entry_bytes(os.path.join(ROOT, rel.replace("/", os.sep))) for rel, _r in kept)
    freed = sum(size for _rel, size in deleted)
    print("[SUMMARY] keep %d entries (%s) / delete %d entries (%s)"
          % (len(kept), human(kept_bytes), len(deleted), human(freed)))
    for rel, size in sorted(deleted, key=lambda item: item[1], reverse=True)[:5]:
        print("[SUMMARY]   biggest: %s (%s)" % (rel, human(size)))

    if not apply_delete:
        print("[OK] plan only: nothing was deleted (pass --apply to delete)")
        return EXIT_OK
    print("[INFO] deleting %d entries" % len(deleted))
    failures = apply_plan(deleted)
    if failures:
        for rel, why in failures:
            print("[FAIL] could not delete %s: %s" % (rel, why), file=sys.stderr)
        print("[FAIL] %d of %d entries were not deleted" % (len(failures), len(deleted)), file=sys.stderr)
        return EXIT_DELETE_FAILED
    print("[OK] deleted %d entries, freed %s" % (len(deleted), human(freed)))
    if windows_left:
        print("[FAIL] orphan window(s) this tree's plan named could not be collected (see the [ORPHAN]"
              " lines above)", file=sys.stderr)
        return EXIT_WINDOWS_LEFT
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
