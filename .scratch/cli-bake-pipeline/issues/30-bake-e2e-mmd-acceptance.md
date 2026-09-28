# 30: bake 的端到端验收（真实 MMD 重放烘出的 VMD）—— ★ 通过，且逐帧 bit-exact

**Status:** done（2026-09-28）

## 这是什么

ADR-0004 的 Consequences 第 1 条写着：「烘焙产物在 MMD 中重放时，必须逐帧等于 MikuMikuDream 中所示 —— 这是烘焙语义**唯一的端到端证明**」。本票就是那次验收。

## 采集物（仓库外；README 在 `.dsh/ground/collect3/bake-append-translate/`）

- **烘出的动作**：`append-translate_baked.vmd`（sha256 `a552eef860bffaeb171a6852443aa22691292e6a6cd05707ba294ff8d95a579c`，93 骨键 / 0 形态键 / **0 相机段**），由 `bake --profile profiles/stable.json --substeps 2 --start 0 --end 30` 产出（manifest 同目录）。
- **真实 MMD v9.32 真值**：`out/oracle.jsonl`（155 采样 = 31 帧 × 5 骨）+ `out/provenance.json`（本地 13:29 采）。采集配置走 `<MMD>/mmdbridge_scripts/mmd_oracle_collect.config.json`。

## 硬门槛：先证「这份真值是关于这份字节的」

| 记录 | provenance 里记的 sha256 | 实际文件 sha256 | 判定 |
|---|---|---|---|
| model `assets/fixtures/append-translate.pmx` | `cda86219d76119d9a7edeb4af87a78f0afae4892727f85592e169c3b344c648e` | 同左 | **MATCH** |
| motion `append-translate_baked.vmd` | `a552eef860bffaeb171a6852443aa22691292e6a6cd05707ba294ff8d95a579c` | 同左 | **MATCH** |

## 判定（判据在采集**之前**就写死在 README 里）

| 骨 | 烘出动作（MMD） | 原始动作（MMD） | 期望 | 判定 |
|---|---|---|---|---|
| 移動付与子1 | +9.000000 | +9.000000 | +9.0 | OK |
| 移動付与子2 | +4.500000 | +4.500000 | +4.5 | OK |
| 対照 | +0.000000 | +0.000000 | 0 | OK |
| 付与親 | +9.000000 | +9.000000 | — | — |
| 全ての親 | +0.000000 | +0.000000 | 0 | OK |

（位移 = 帧 30 − 帧 0 的世界 x。）**失败形态「+18.0 = 位移翻倍」没有出现。**

## 逐帧比对（不只是终值）

| 比对 | max abs diff | 出问题的位置 | 覆盖 |
|---|---|---|---|
| **MMD(烘出) vs MMD(原动作)** | **0.000000e+00** | 无 | 31 帧 × 5 骨 × 16 分量 = **2480 个数字** |
| 同上，只比平移列（3/7/11） | **0.000000e+00** | 无 | 465 个数字 |
| 我们侧回放 vs MMD(烘出) | **4.632569e-09** | `付与親 @f8 m[3]` | 2480 个数字 |

⇒ **MMD 重放烘出动作与原始动作逐帧逐分量完全相同（差是 0，不是 1e-9）**；我们侧与 MMD 的差就是那个已知的 float32 往返地板 4.63e-09（与票 C3 的数值一致）。

★ 那个 **0 值得强调**：两份**都是 MMD 自己算的**，而它们走的是**不同的路径**（原动作靠付与链的间接性；烘出的动作是纯 FK、付与已被逆变换吸收）却落在同一组值上 —— 这正是 bake 的语义。

## 证到哪 / 没证到哪

**证到**：① 付与链（率 1.0 / 0.5）的烘出产物喂回真实 MMD **逐帧 bit-exact**；② bake 的付与逆变换（减掉付与親的**动画**平移，票 C3）在真实 MMD 上成立，端到端闭环；③ 模型动作带 0 相机段时 MMD 完整读到它（与用户判定的约定一致）。

**没证到**：① 本数据集**不含 IK / 物理 / 形态**（`rigid bodies=0 / joints=0`，5 根骨全无 IK）⇒ 对「帧 0 IK-off 键」（由 `ikoff-bakeshape` 单独证过）与物理载荷的 bake 都无关；② 只覆盖 1 模型 / 1 动作 / 5 骨；③ `provenance` 是 **`/1`（旧采集器）**：`switches` 三键全 `null` = **未记录**（不是「当时关着」），`collector_sha256: null` ⇒ `<MMD>/mmdbridge_scripts/` 里那份脚本是**票 27 之前的**。本数据集物理为空、无 IK、无形态 ⇒ 不影响本次结论；清单 §1 已补「重装 + 验版本」一步。

## 复现命令（仓库根起）

    python .dsh/qa/collect3_verify.py        # 硬门槛 + 终值判据
    python .dsh/qa/collect3_frame_cmp2.py    # 逐帧比对

## Comments

- 判据与失败形态**先写进 README 再去采**（票 26 的同一纪律：不能事后挑判据）。
- 采集**一次就过**，没有再采第二次 ⇒ 这份真值是「第一次看到的结果」，没有挑选空间。
- 入库（`assets/oracle/**`）属票 28 的记账面工作（要同时动 `status.json` 与计数钉子）。
