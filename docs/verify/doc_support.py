#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`docs/verify/**` 的公共件：**仓库根**与**读文本**的唯一实现。

这一份存在的理由与其他目录同一条纪律（一个事实只有一份）：搬过来的每个判据都要读仓库里的文档，
而 `docs/verify/` 比 `tests/` **深一层**（`docs/verify/x.py` -> 仓库根 = 上三层）。
如果每个文件各写一遍层级推导，推错一层会**静默**读不到文件（或读到隔壁那份）——
那是「判据自己坏了却看起来在守」的经典形态。

★ 判据要判**内容**：`read()` 只把它当文本读（行尾无关），不做「归一化之后再比字节」的勾当。★

`--root` 的注入路（反证用）：入口 `run_all.py --root <DIR>` 会把 `ROOT` 改到另一棵树；
所以各判据必须写成 `doc_support.ROOT` / `doc_support.read(...)`（**不许** `from doc_support import ROOT`，
那样改不动）。
"""
import os

#: 判据本体住的目录：<repo>/docs/verify
HERE = os.path.dirname(os.path.abspath(__file__))
#: 仓库根：<repo>（docs/verify -> docs -> <repo>）
ROOT = os.path.dirname(os.path.dirname(HERE))


def read(*parts):
    """读仓库里的一个文本文件（utf-8，行尾无关）。"""
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def flat(text):
    """把空白全部去掉（与 `tests/test_02_discipline_docs.py` 原来的 `flat()` 同一口径）。"""
    return "".join(text.split())
