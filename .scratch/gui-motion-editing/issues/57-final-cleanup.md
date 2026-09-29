# 57: 终局清理 —— 真删"已被证明可删"的第三方副本 + 一次性清工作树

**Status:** proposed（**等票 55b / 56 落地后执行**）
**决定人**：用户 ——「工作树暂时不动，等所有工作完成一次性清」+「**不保留 hutao 和 tok 的任何依赖或摘要**」。

## 0. 执行前的盘面（2026-09-30 实测）
* 工作树 **52** 个、本地分支 **54** 个、★ 未并入 master 的分支 = **0**（除在飞那一支）★；`.dsh/wt` 占 **15 GB**；
* 一次性物：`.dsh/*.log` **82** 个（约 20 MB，含历次 `integration-*.log`）、`.dsh/spike/**`（若有）；
* 工作区游离物：`?? --model/`（某次命令把 `--model` 当路径造出来的目录）、`?? nul`（已知 Windows 产物）；
* ★ **保留（(b) 类，库可以依赖）** ★：`.dsh/tda`(41 MB) / `.dsh/lamb`(5 MB) / `.dsh/qt`(318 MB) / `.dsh/vendor`(281 MB)；
* (c) 类缓冲：`.dsh/ground`(45 MB)。

## 1. 真删本机副本（★ 每条都要有"删了不红"的判据 ★）

| 删什么 | 为什么已证明可删 | 证据 |
|---|---|---|
| `.dsh/ground/collect2/cam-authored{, -2}.vmd` | 消费者已改读 `assets/mmd-authored/` | 票 52（臂 A/A′/B 三种模拟全绿 0 skip） |
| `.dsh/ground/{hutao,tok.vmd,tok-baked-hutao.vmd,_recon,oracle}` | 21 模块依赖已清（票 51）；余 8 模块由票 55b 改向 | 票 51 §B（279 条全绿 0 skip）+ 票 55b |
| `.dsh/ground/**` 里**没有**消费者的其余条目 | 同上 | 逐个 grep 消费者 |
| 一次性物：`.dsh/*.log`、`.dsh/spike/**`、`--model/`、`nul` | (a) 类，永不可依赖 | `docs/agents/dsh-layout.md` |

★ **消费掉再删**（(c) 类缓冲里**还有消费者**的真值）★：要么入库（票 28/48 先例），要么把**数字 / sha256 / 命令摘要**进 ADR 或票面**再删**。

## 2. 判据（★ 验收自己证明自己 ★）

1. ★ **删完后再跑一次全量** ⇒ **绿 + `[SKIP-CENSUS]` 0 条** ★（出现红/skip ⇒ 说明**还有依赖** ⇒ **回退**并把"是谁依赖它"登记进票面）；
2. **反证**：故意把某份被删副本的名字留在一处用例里 ⇒ 移走副本后**必须红**（票 51 已实测过一次：`GroundTruthBroken: …但这次要用的文件不在…`）；
3. **`git grep` 证据表**：受版本控制文件里 **0 处** hutao/tok 的 sha256 / 字节数 / 统计 / 消费清单 / EULA 原文（票 56 产出，本票复核）；
4. ★ **删工作树之前逐棵确认**：`git log master..<branch>` 为空（已合）**或**其未合部分**已有落盘结论**（摘录进票面/ADR）★ —— **不许**让证据随工作树一起消失。

## 3. 清工作树（**用户明示"最后一次"**）

* `git worktree remove --force` 逐棵 + `git branch -D` 已合分支（目标 **52 → 1**）；
* 删完复核：`git worktree list` 只剩主检出、`git branch --no-merged master` 只剩在飞那一支；
* **不动** `.dsh/{tda,lamb,qt,vendor}`；`.dsh/ground` 按 §1 处置；`.dsh/*.log` 全删。
