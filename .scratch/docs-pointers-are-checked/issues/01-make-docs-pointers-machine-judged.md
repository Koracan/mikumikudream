# 01: 让 docs/** 里的 file:line 指针由机器判

**What to build:** 仓里今天**没有一条判据读 `docs/**`** —— `docs/adr/*.md` 与别的文档里那些 `path:line` 指针可以指向一个不存在的文件、或指向一个完全不相关的位置，而整跑照样绿。这一票把"指针必须指到真东西"这条做成判据（形状照 SKILL 那一族指针判据：路径必须存在、行号必须落在点名的那一行 / 那一节），并且**先把现有指针扫一遍**、把已经漂了的逐条修正。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## 怎么发现的

拆长文件那一票（`.scratch/splitting-long-files/`）批 3 里改了 14 处指向 `tests/test_77_physics_invariants.py` 的 ADR 指针；核对时发现：那些 `:NNN` **在搬迁之前就已经漂了** —— 一处 `:1462` 指的类在搬迁前住在 `:1914`，另一处 `:1353` 指的类其实住在 `tests/test_111_one_world_machinery_two_policies.py:625`（**从来不在** test_77 里）。

今天读 `.md` 的机器只有四条，没有一条读 `docs/`：

- `tests/test_io_docs_pins.py`（`src/io/**` 那几份）；
- `tests/test_84_skill_pointers.py`（SKILL 的行号必须落在它点名的那一节标题上）；
- `tests/test_84b_packaged_api_doc.py`（同一件事的包里那一半，全量档）；
- `tests/test_69_strings_point_at_real_things.py`（产品字符串 + `licenses/` 那两份里的路径，全量档）。

## 验收

- [ ] 一条判据（或一族）在**快档**里判：`docs/**` 里的 `path:line` 指针 —— 路径必须存在；给了行号时，那一行必须落在它点名的那一行 / 那一节（**判形状与集合，不判措辞**；空行 / 注释 / 标题怎么算，按既有那条 SKILL 判据的口径来，别再造一套）。
- [ ] **反证**：把一条指针的路径弄坏、把另一条的行号挪一行 ⇒ 都必须红并点名那一处（先红 → 修好 → 转绿的原始输出贴上）。
- [ ] **先扫现状**：漂了的逐条修正（只改指针那一段，**正文一个字不动**）；确实没法修的登记成例外并写**非空**理由，不许把判据放宽成"只判路径存在"就算交差。
- [ ] 登记进测试机器：档位（快档）与理由非空；它不起窗口 ⇒ **不进**窗口冷启预算表，双向对账要干净（`cold_start_budget_problems() == []`）。
- [ ] 读数：`mise run build` + 快档 0/0/0（贴结果文件路径与计数行）；动了测试机器那两半就加 `--tier self-test`。

## Comments

- tech lead 记（2026-10-14）：这一票是拆长文件那批工作里冒出来的缺口，**不进**任何在飞 feature 的依赖链。它只动 `tests/`（新判据 + 名单）与 `docs/**` 里已经被证伪的指针行 —— 与在飞的 cli-session-host 那批不冲突，随时可开。
