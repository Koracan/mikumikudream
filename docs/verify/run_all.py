#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档契约判据的**显式入口** —— 默认**不进**全量套件。

住在这里的判据判的是**文档说了什么**（`docs/**`、`AGENTS.md`），不是产品的行为。
它们**故意**不在 `tests/run_all.py` 的 glob（`tests/test_*.py`）里：

* 改产品时不该被文档措辞绊住；
* 改文档时必须有人**真的**跑一遍（所以这里有入口，且 `AGENTS.md` 点到它）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：

    <python> docs/verify/run_all.py                      # 跑全部（rc=0 绿 / 1 有失败或出错 / 2 环境或参数错）
    <python> docs/verify/run_all.py --list               # 逐模块列出它发现的用例数（证据）
    <python> docs/verify/run_all.py --pattern <glob>     # 只跑匹配的模块
    <python> docs/verify/run_all.py --root <DIR>         # 判另一棵树（反证：拷一份 + 把文档改坏）

★ 纪律（与 `tests/run_all.py` 同）★

  * **不打印就看不见**：跑完必须打印「扫到几个模块 / 几条用例 / 跳过几条」，否则「没跑」会装成「绿」；
  * 这里的用例**没有 skip 这条路**（判的都是仓库里的文本，全在盘上）；真出现 skip 就逐条打印理由；
  * rc 约定与 `tests/run_all.py` 一致（0 全绿 / 1 有失败或出错 / 2 环境或参数错）。
"""
import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import doc_support  # noqa: E402 —— 仓库根 / 读文本的唯一实现


def discover(pattern):
    loader = unittest.TestLoader()
    return loader.discover(HERE, pattern=pattern, top_level_dir=HERE)


def iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            for test in iter_tests(item):
                yield test
        else:
            yield item


def census(pattern):
    """(模块相对路径 -> 用例数, 总用例数)：`--list` 与跑完之后的计数都用这一份。"""
    per_module = {}
    for test in iter_tests(discover(pattern)):
        module = test.__class__.__module__
        per_module[module] = per_module.get(module, 0) + 1
    total = sum(per_module.values())
    return per_module, total


def module_path(module):
    """模块名 -> 仓库内相对路径（判据只住 docs/verify/，所以前缀是常量）。"""
    return "docs/verify/%s.py" % module


def main(argv=None):
    parser = argparse.ArgumentParser(description="文档契约判据（docs/verify/）")
    parser.add_argument("--pattern", default="test_*.py", help="只跑匹配的模块（默认 test_*.py）")
    parser.add_argument("--list", action="store_true", help="只列模块与用例数，不跑")
    parser.add_argument("--root", metavar="DIR", help="判另一棵树（把仓库根指过去；反证用）")
    args = parser.parse_args(argv)

    if args.root:
        doc_support.ROOT = os.path.abspath(args.root)

    per_module, total = census(args.pattern)
    print("[DOC-VERIFY] 模块 %d 个 / 用例 %d 条" % (len(per_module), total))
    if args.list:
        print("== 逐模块（docs/verify/）==")
        for module, count in sorted(per_module.items(), key=lambda item: (-item[1], item[0])):
            print("%5d  %s" % (count, module_path(module)))
        return 0 if total else 2
    if not total:
        print("[DOC-VERIFY] 一条用例都没扫到（判据面空了）—— 这不是绿")
        return 2

    result = unittest.TextTestRunner(verbosity=2).run(discover(args.pattern))
    print("[DOC-VERIFY] 用例 %d 条 / 失败 %d / 出错 %d / 跳过 %d"
          % (result.testsRun, len(result.failures), len(result.errors), len(result.skipped)))
    for case, reason in result.skipped:
        print("[DOC-VERIFY] 跳过 %s：%s" % (case, reason))
    if result.wasSuccessful():
        print("[DOC-VERIFY] OK")
        return 0
    print("[DOC-VERIFY] 有失败（见上）")
    return 1


if __name__ == "__main__":
    sys.exit(main())
