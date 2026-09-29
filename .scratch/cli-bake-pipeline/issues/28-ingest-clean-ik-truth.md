# 28: 把「干净 IK 真值」（collect2 的 -nocam 两份）入库到 assets/oracle/**

**Status:** proposed（2026-09-28 起**已交给阶段 2 的实现者**；会同时动 `status.json` 与几处计数钉子，宜与其它记账改动一起做）


**交接**：2026-09-28 起交给**阶段 2**（`.scratch/gui-motion-editing/`）的实现者 —— 它要动的「记账面」
（`status.json` 普查数 + 几处计数钉子）与阶段 2 正在改的是同一片地。
交接文档（真值现状 + 采集资源准备指南）：`%TEMP%\mikumikudream-handoff-ticket28-truth-collection-2026-09-28.md`。

## 为什么记这一条

票 16 的前提被推翻后，**干净**的 IK 语义证据只在仓库外：

- `.dsh/ground/collect2/ikon-nocam/ikon-nocam.vmd`（MMD 里 左ひざ **移动** ⇒ IK 段被读到、双向可控）
- `.dsh/ground/collect2/ikoff-nocam/ikoff-nocam.vmd`（MMD 里 左ひざ **0.0000** ⇒ 遵守了帧 0 的 IK-off 键）

这两份的 `out/{oracle.jsonl,provenance.json}` 是**真实 MMD v9.32** 采集，并且与仓库样机 `assets/fixtures/ik-toggle-{on,off}-nocam.vmd` **逐字节相同**（各 386 字节，`cmp` 无声）⇒ 「那两份真值适用于仓库样机」靠的就是这条字节同一性（票 26 已把它钉成断言，但 `.dsh/ground/` 在仓库外，换机器会 **skip**）。

## 入库时要一起做的（缺一不可）

1. 目录与文件沿用票 19 的形状（`oracle.jsonl` / `provenance.json`），采样名不得与既有 7 份顶点级 / 4 份骨骼级冲突。
2. **`assets/oracle/status.json` 必须同步**：它逐条钉着 `collected` / `default_oracle_missing` / `collected_vertex_samples` 的 sha256；新增条目会改变普查数。
3. **计数钉子必须一起改**（它们是那类「样机集合长大」用例的基线）：至少 `tests/test_19_vertex_oracle_samples.py` 与 `tests/test_09_oracle.py` 里与样本数/普查相关的断言。
4. **必须如实标注这两份 provenance 的两代形状**：它们是 `/1`（当时采集器还没有 `switches` / `vertex_stream`）⇒ 读侧按 `/1` 判**未知**，不许把 `null` 当成「当时确实关着」。
5. 顺手记一句「顶点流晚 1 帧」的适用性：这两份是**骨骼级**采集、没有顶点流 ⇒ 该字段不适用，但要让读者知道**为什么没有**。

## 为什么现在不做

① 会同时动 `status.json` 与计数钉子，属**记账面**改动，单独做容易与别的票互相踩；② 与「帧 0 物理初值口径」那条未决语义无关，不阻塞里程碑 1；③ 现有引用（票 16 / 票 25 / plan §21.4）已经指向这些文件 ⇒ **证据没丢**，只是还没进仓库台账。

## 验收标准（派发时用）

- 入库后 `assets/oracle/status.json` 的普查数与新增条目一致，且**逐条 sha256** 钉住新文件；
- 一条**能红**用例：把某条 provenance 的 sha256 改 1 位 ⇒ 红；
- 换机器（`.dsh/ground/` 不存在）时，仓库内的**入库副本**仍然可用 —— 这正是入库的意义。



