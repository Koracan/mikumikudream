# 21: skip 的那条路**自己会炸**：缺便携构建时便携用例不是 skip 而是 `TypeError`

**What to build:** 让"该 skip"的场景**真的 skip**（rc 0、理由齐全、`[SKIP-CENSUS]` 逐条列出它找过的路径与取回命令），而不是抛 `TypeError` 变成 errors。

**Blocked by:** 15（都在动 build/test 周边；谁先都行，但别并行）

**Status:** ready-for-agent（**登记件**；两个 agent 各自撞到，都如实记了）

## 为什么

票 17-B 作废的那次基线跑留下一句话：`Ran 1540 / FAILED (failures=1, errors=10, skipped=3)`，其中 **errors 来自便携用例在 Python 3.14 上 `skipTest()` 的调用签名**；票 16 的回报里也把同一个东西写成"the pre-existing skipTest TypeError aside"。
也就是说：**在一个"该 skip"的场景里（缺便携构建 / 没有 Qt / 没有真资产），测试不是 skip 而是 error**。

这与 `docs/agents/test-disciplines.md` §2 直接冲突（"skip 必须打印原因与它找过的所有路径"）—— 那条纪律存在的**唯一场景**就是"东西没装好"，而那条路现在会炸。
而且它对**新克隆的人**最不友好：按 README 走之前跑一次，看到的是一堆 errors，看不出"其实是缺哪个构建"。

## 交付物 / 验收

- [ ] 修好那条 skip 路（Python 3.14 的 `unittest` 签名 / 调用方式对齐），让"缺便携构建"这一场景**逐条 skip 并打全理由**（缺哪个文件、按顺序找过的候选路径、取回命令）。
- [ ] **会红的判据**：在"便携构建不存在"的场景下（可临时改名 `build/portable-build` 或用测试自己的夹具）跑那几条便携用例 ⇒ 断言 **rc=0 + 它们被记为 skip + 理由里含取回命令**；把 skip 路弄回"会抛异常"⇒ 红。
- [ ] **同类普查**：全仓 `skipTest(` / `unittest.SkipTest` 的用法逐处核一遍**在缺件场景下是否真的 skip**（不是只在"已装好"的机器上绿）。
- [ ] 不许改产品代码；不许新增"永远会 skip"的用例；全量（正常场景）⇒ OK + `[SKIP-CENSUS]` 跳过 0 条、用例数不变。

## 纪律

1. **skip 是产品的一部分**：它要在"东西没装好"时**说清楚缺什么、去哪拿**，而不是把责任推成 error。
2. 判据要在**缺件场景**下也能跑（这正是 anti-flake 的做法：不依赖这台机器装了什么）。