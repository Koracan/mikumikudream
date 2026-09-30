# 01: 退役「摘要清零」判据（工具 + 闸门用例）

**What to build:** 把一次性清理判据连同它的闸门用例删掉，并收掉所有指它的引用。

**Status:** 已实施（原始输出与计数见 Comments）

- [x] 先记录退役前的**最终一次运行**（判据在本树上是绿的）
- [x] **成对删** `tools/check_purged_summaries.py`（936 行）+ `tests/test_56b_purged_summaries_guard.py`（27 条）
      —— 判据放 `tools/` 没人跑就是票 56b 的原始病根，所以不许只删一半
- [x] 收引用：`tools/check_sha256_implementations.py` 的「同一先例」注释；`.scratch/**` 里把它当**命令**的两处
      （eol 票 04、票 57）加退役补记（**不重写**它们的结论）
- [x] **不动** `scripts/mmd_oracle_collect.py:80`（改它 = 改采集器字节身份，另开票）
- [x] 保留 `test_60` / `test_61` 两对（裁决见 `spec.md`）
- [x] 全量复跑：绿 + skip 0（计数见 Comments）

## Comments

**退役前的最后一次运行**（`<python> tools/check_purged_summaries.py`）：

    [SUMMARY] 扫描 541 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 95 处 / D 文档面长十六进制 51 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）/ E tests+.scratch+src+assets 见证语境里的测量 0 处（类别登记豁免 11 处）
    [OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的摘要 / 外部来源字节数、tests+.scratch+src+assets 面上没有挂在见证语境旁的测量（E 的类别登记表那几条豁免由 verify_registry 与反证盯着）
    RC=0

**名字清点**：那两份见证的名字在受版本控制的文件里只剩 `.scratch/**` 的历史票面与 `scripts/mmd_oracle_collect.py:80`
（运行期体积警告，故意不动）。

**计数**（判据删掉之后的第一次全量，与本轮搬家同一棵树）：

    Ran 1306 tests in 700.128s / OK / [SKIP-CENSUS] 跳过 0 条 / 0 ERROR

拆账：**1344**（删前）− **27**（本票删的 `test_56b`）− **13**（搬到 `docs/verify/` 的文档判据）
+ **2**（新增的安全网 `tests/test_doc_verify_manifest.py`）= **1306**。搬家那一半的账见
`.scratch/verify-suite/issues/02-doc-verify-suite.md`。

**退役后的名字清点**（`git grep -l -i -P 'hutao|tok(?!en)' -- .`，受版本控制的文件）：只剩
`.scratch/gui-motion-editing/issues/56-purge-the-summaries.md`（历史票面）与 `scripts/mmd_oracle_collect.py`
（运行期体积警告，故意不动）。`git grep -n check_purged_summaries` 只剩 `.scratch/**` 的历史与补记。
