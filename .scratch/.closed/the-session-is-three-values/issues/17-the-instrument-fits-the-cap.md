# 17: 器械回到 1500 行以内

**What to build:** `tests/the_shadow_tree_runs.cpp` 在 main 上是 **1644 行**，超了硬规矩（代码文件 ≤1500 行，超了按概念拆）。09b 已经把它拆出 `tests/the_probe.h` 与 `tests/the_gizmo_probe.cpp`，但每票还在主文件里加探针，于是又长回去了。这一票把它拆到符合上限，并且**让下一票加探针时不会再长回主文件**。

**Blocked by:** 07c1、06b、07c2（三票都在往这个文件里加探针，先让它们落地）

**Status:** ready-for-agent

- [ ] 每个探针族一个文件：`tests/probes/probe_the_state.cpp`、`probe_the_rows.cpp`、……（或按现有三份的形状再分，取更少文件的那种）
- [ ] `tests/the_shadow_tree_runs.cpp` 只剩：注册、探针表、总账——**目标 ≤300 行**
- [ ] 每一份都 ≤1500 行；一份文件里一个概念
- [ ] 器械步数与失败数**逐字不变**（拆开不是改行为）：贴拆前/拆后同一份输出的 diff
- [ ] 红证：随便改一条 `check` 为假，拆完之后仍然 exit 2 并打印 `[FAIL]`
- [ ] `src/` 零改动；不进任何档

## Comments

拆的时候**别改断言的语义**：这一票是搬运。任何"顺手改进"都留给它自己的票。

拆完在 `docs/agents/test-disciplines.md` 或报告里写一句"新的探针放哪、主文件只剩什么"，这样下一票的人不会又把探针加回主文件。
