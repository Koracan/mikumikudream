# 09: 把剩余产品模块按同一把尺子扫完

**What to build:** 对 `tests/test_*.py` 里尚未进样张、且不在 `SELF_TEST_ONLY` 的模块做 §0.3 审计，产出 `.scratch/test-cleanup/audit-03-remaining.md`，格式与 `audit-03.md` 相同：一行一条断言，候选逐条、留的按用例合并列全行号；helper 根因一行、调用者全列；另附模块级移档表。

**Status:** ready-for-agent
**Type:** research
**Worktree:** `.dsh/wt/tc09`（branch `test-cleanup/09-audit-rest`）
**Files:** 只写 `.scratch/test-cleanup/audit-03-remaining.md`。不改任何测试文件、不改产品。
**Depends on:** 无

- 按 `spec.md` 的裁决规则；`audit-03.md` 的样张是格式样板。
- 排除样张里的 7 个模块、`SELF_TEST_ONLY` 的模块、`tests/*.cpp` 见证与 fixture 生成器。
- 先做按名字/形状最像的一批（状态行、账本、读数、文本、计数、布局），再做数值/golden 的第二遍；两遍都进同一份文件。
- 每条候选必须带：原文、拦的真事、一个具体的合法产品改动会让它红在哪、动作、改写目标。
- 若某个模块需要跑测试才能判，不跑；在表里写"需要一次读数"并列进待办。

**Acceptance:**
- [ ] `audit-03-remaining.md` 覆盖所有剩余产品模块（每个模块至少一行结论：候选或"留/无 §0.3"）。
- [ ] 顶部计数表：模块数、行数、删/改/留。
- [ ] 没有改任何测试文件（`git status` 只显示新增的 audit 文件）。
- [ ] 提交到分支，回报 branch + sha + 覆盖的模块数。
