#!/usr/bin/env python3
"""测试临时文件的**唯一落点**：`<repo>/build/test-tmp/`。

一次整跑里每个模块拿自己的子目录（`tmp_dir("<模块>")`），于是 `ls build/` 里只剩构建树自己的东西
（`CMakeCache.txt` / `src/` / `mmdm.exe` / `test-results/` / `dist/` …），零散临时文件全在
`build/test-tmp/` 这一层里；`mise run clean` 的计划也就只有这一条要删。

**为什么要有这一份**：`tests/run_all_lock.py` 的整跑锁（同一个 checkout 只允许一份整跑）认的就是这个
目录 —— 每一处自己拼 `"build"/"test-tmp"` 的写法都是第二份实现，两份迟早会让锁守着一个没人用的目录，
或者让某个模块的产物落到锁管不到的地方（那正是 "第二份整跑把第一份的产物删掉" 那条实测的由来）。
新用例要 scratch 时 `import tmp_root`，别再拼第二份；这条纪律由**自检档**的
`tests/test_scratch_files_have_one_root.py` 钉住（它判的是测试机器本身：一处实现 + 构建树根上不许有
零散落点，跑法 `mise run test --tier self-test`）。
"""
import atexit
import os
import shutil
import stat

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 测试临时文件的根：`<repo>/build/test-tmp/`。
TEST_TMP = os.path.join(ROOT, "build", "test-tmp")


def tmp_dir(name):
    """这个模块自己的临时目录：`<repo>/build/test-tmp/<name>/`。

    只算路径，**不建目录**：调用方自己 `os.makedirs(path, exist_ok=True)`（有的模块要先
    `rmtree` 再建，建在这里会把那一步藏掉）。
    """
    return os.path.join(TEST_TMP, name)


#: 这一次整跑自己的戳：**只有 pid**。不取钟 —— 判据这一半不许读这台机器的钟（那是既有一条判据钉着的规矩），
#: 而“这一次”与“别人那一次”靠 pid 就分得开：活着的进程 pid 两两不同，同一次整跑里每个块各是一个进程、
#: 各得各的名字。pid 被复用而留下的**旧**目录由下面那个存在性循环避开（不读钟也能做）。
OUTSIDE_ROOTS = []
OUTSIDE_STAMP = "%d" % os.getpid()


def outside_tmp_dir(name):
    """`%TEMP%` 下**这一次整跑**自己的落点：`<TEMP>/<name>-戳/`。

    为什么需要它：有几个夹具要在**仓外**造一棵假树（mise 会沿目录往上找配置，放进仓里就会连本仓的
    mise.toml 一起合进来），而它们的落点从前是**进程全局**的同一个名字。于是两条树（或两个会话）
    同时跑档位时，一边的 wipe 会把另一边正在读的现场删掉 —— 实测：成片的 FileExistsError /
    FileNotFoundError，而红的是别人那棵树的进度，不是自己改坏了什么。

    戳让“这一次”与“别人那一次”分开：同一次整跑内部名字稳定（各条用例共享同一棵假树），跨整跑不撞。
    拿不到 TEMP 时退到 `<repo>/build/`（与从前一样）。落点是**一次性**的：用完由调用方自己的
    `tearDownModule` 收掉。
    """
    base = os.environ.get("TEMP") or os.path.join(ROOT, "build")
    path = os.path.join(base, "%s-%s" % (name, OUTSIDE_STAMP))
    bump = 1
    while os.path.exists(path):   # 旧跑留下的同名目录（pid 被复用）：换一个名字，不碰它
        path = os.path.join(base, "%s-%s-%d" % (name, OUTSIDE_STAMP, bump))
        bump += 1
    OUTSIDE_ROOTS.append(path)
    return path


def _remove_tree(path):
    """收一棵假树：Windows 上只读文件会让 rmtree 半路失败，所以先把属性抹掉。"""
    if not os.path.isdir(path):
        return
    for base, dirs, names in os.walk(path):
        for name in list(names) + list(dirs):
            try:
                os.chmod(os.path.join(base, name), stat.S_IWRITE)
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


def _remove_outside_roots():
    for path in OUTSIDE_ROOTS:
        _remove_tree(path)


atexit.register(_remove_outside_roots)
