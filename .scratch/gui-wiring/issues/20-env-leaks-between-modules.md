# 20: 环境泄漏：两个模块改了 `FAKE_MMD_*` / `MMDM_ORACLE_CONFIG` 从不还原

**What to build:** 让那两个模块（以及任何未来的模块）在用例结束后**环境原样**；并把"谁动了环境"这件事变成可判的。

**Blocked by:** —

**Status:** ready-for-agent（票 16 顺手发现的，tech lead 立此票）

## 为什么

票 16 做 AST/环境扫描时发现：`tests/test_09_oracle_vertices.py:136-140` 与 `tests/test_27_collect_semantics.py:220-225` 往 `os.environ` 里塞了 `FAKE_MMD_BASE` / `FAKE_MMD_START` / `FAKE_MMD_END` / `FAKE_MMD_FPS` / `MMDM_ORACLE_CONFIG`，**从不还原**（同文件的别处用了 context manager，这两处没有）⇒ 泄漏给**后面每一个模块**的子进程。

实测结论（票 16）：这两个变量**不是**那条真资产红案的载体（把它们注入一次导出，产物 sha256 不变；`src/` 里也没人读它们 —— 只有 `scripts/mmd_oracle_collect.py` 与 fake bridge 读）。但它让"后面每个模块究竟跑在什么环境里"变成**没人知道的事** —— 这是纪律说的"一条会随未声明参数翻转的判决不是判决"在**测试环境**这一层的形态。

## 交付物 / 验收

- [ ] 那两处（以及全仓同形状的其它处）用 context manager 或 try/finally 还原；改动后 `os.environ` 在用例结束后与用例前**逐键相同**。
- [ ] **一条会红的判据**（行为判据，不是扫文本）：例如在 `tests/run_all.py` 的模块间做一次"环境快照对比"，或在 `unittest` 层面加一个基类/监听器：**某个模块跑完，`os.environ` 必须与跑之前逐键相同**；不满足 ⇒ 红并点名**是哪个键、被哪个模块改的**。
- [ ] 反证：故意让某个模块泄漏一个键 ⇒ 上面那条判据红并点名（贴原始输出）。
- [ ] 不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条；计数账写进票面（新增几条第）。

## 纪律

1. 判据判**行为**（环境是否还原），不许扫测试源码文本（ADR-0018/0019 的裁决）。
2. 这条修的不是"某一次的假红"，是"每个模块跑在什么环境里"这件事的**可知性**。