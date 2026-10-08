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
import os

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
