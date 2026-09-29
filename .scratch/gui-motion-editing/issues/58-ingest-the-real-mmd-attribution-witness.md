# 58: ★ 真 MMD 的「插值曲线归哪根键管辖」见证入库 + 会失败的判据 ★

**Status:** done（实现轮）
**决定人**：tech lead（2026-09-29）。数据已由 tech lead 逐项核过（8/8 通过）。
**分支/树**：`impl/t11-attribution-witness`，工作树 `.dsh/wt/t58`（基线 master `8da8df1`）。
**由来**：票 51 删掉了挂在第三方资产上的 `test_18_interp_curve_attribution.RealOracleTest`（「曲线归属 == 真 MMD」），
并在登记表里写明「替代物 = 新造 2 键稀疏非默认曲线样机 + 一次人工 MMD 采集，那是后续单独的票」。
票 55a 已把**采集材料** `assets/fixtures/two-key-attribution.vmd` 做出来（归属本身一个字都没判）；
本票把用户采回的**真 MMD 数据**入库，并把那条判据立回库内字节上。

## 一句话结论

★ **区间 `(k0, k1)` 的插值曲线归右端点（目标键 `k1`）管辖 —— 与我们的产品行为一致。** ★
⇒ **没有要改 `src/**` 的东西**，本票**不另开**「产品归属错了」的票。
证据：入库的 MMD 逐帧矩阵在帧 1..29 上与我们（右键归属）最大测地角 **0.033669°**（帧 23）；
把两根键的块**对调**（= 左键归属）后最大 **72.606204°**（帧 10）。差三个数量级。

## 数据在哪 / 入库了什么（★ 零改动 ★）

| 项 | 值 |
|---|---|
| 来源 | `.dsh/ground/collect/t11-two-key-attribution/out/{oracle.jsonl,provenance.json}` |
| 入库 | `assets/oracle/t11-two-key-attribution/`（逐字节复制；`cmp` 无声） |
| oracle.jsonl | 186 行（6 骨 × 31 帧），sha256 `2162a149ab55b5431365783fae8bb3bd677cd6ebe50a43307ca4f380ff8af0b2` |
| provenance.json | sha256 `ac64f0a10691e68881532207c5532fc598a3f87ee3f22998151d7ed6719394ad` |
| 模型 pin | `assets/fixtures/single-leg-ik.pmx` `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d` |
| 动作 pin | `assets/fixtures/two-key-attribution.vmd`（296 B）`ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334` |
| collector | `scripts/mmd_oracle_collect.py` `674749c841f1984a56523fce5d5b165e98a02557da6acdab4a9199dbc317aafb` |
| 采集体 | `provenance.schema = "mmdm.oracle.provenance/2"`（★ **第一份入库的 /2** ★；`switches` 在、`physics_reset=false` 布尔、`collector_sha256`/`collector_path` 在、`vertices: "none"` ⇒ 无 `vertex_stream` —— 那是「没有那条流」，不是漏记） |
| 入库改动 | **零改动**：`model`/`motion` 的路径本来就指向 `assets/fixtures/` 的 basename、sha256 本来就命中 ⇒ 没有 `ingest` 块（对照票 28 的「只改一处」） |

★ 读侧口径 ★：这份**不是** `/1` ⇒ 开关值不是 UNKNOWN，而是逐字记下来的；`check_provenance_schema` /
`check_provenance_inputs` 对它有牙（`tests/test_58_real_mmd_attribution.py` 断言这一点）。
**不许**把它降成 `/1`（那会把「记录了 = false」读成「未知」），也**不许**升版。

## 归属答案与逐帧证据（读的就是入库字节 + 入库样机）

命令（`--allow-stale-binary` **没有**用到；见「静默风险」）：

    mmdm dump_bones --model assets/fixtures/single-leg-ik.pmx \
        --motion assets/fixtures/two-key-attribution.vmd --start 0 --end 30 --output ours.jsonl

互换实验：把两根键的 64 字节插值块**对调**写进副本（`ff9d72d4…` → `30ca2639…`，只差 **80** 个字节），
再跑同一个 `dump_bones` ⇒ 那份结果就是「左键归属」的产物（我们的求值器取右键的块）。

| 帧 | MMD 角 | 我们角 | 互换块角 | MMD−我们（测地角） | MMD−互换块 |
|---|---|---|---|---|---|
| 0 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| 1 | 27.5807 | 27.5807 | 0.3115 | 0.0000 | 27.2693 |
| 5 | 67.3018 | 67.2939 | 2.3971 | 0.0000 | 64.9047 |
| 10 | 79.8676 | 79.8640 | 7.2614 | 0.0000 | **72.6062**（最大） |
| 15 | 84.8181 | 84.8191 | 15.4757 | 0.0000 | 69.3424 |
| 20 | 87.3549 | 87.3561 | 28.6681 | 0.0236 | 58.6868 |
| 23 | 88.3574 | 88.3555 | 40.3366 | **0.0337**（最大） | 48.0208 |
| 29 | 89.8007 | 89.8000 | 82.0226 | 0.0000 | 7.7780（最小） |
| 30 | 90.0000 | 90.0000 | 90.0000 | 0.0000 | 0.0000 |

（完整 31 帧的表在 `tests/test_58_real_mmd_attribution.py` 的 stdout；节点的「角」= 相对单位旋转的测地角。）

* ★ **输入一致性** ★：帧 0 / 帧 30 上我们的世界矩阵与 MMD **逐位相同**（测地角 `0.000000000°`，
  平移 0.0）⇒ 输入一致，中帧的对比算数。
* **我们（右键归属）vs MMD**：帧 1..29 最大测地角 **0.033669°**（帧 23）、最大旋转分量差 **1.270e-04**（帧 5）。
* **互换块（左键归属）vs MMD**：帧 1..29 最大 **72.606204°**（帧 10）、最小 7.778049°（帧 29）、
  最大旋转分量差 8.915e-01（帧 7）。

## 判据 + 反证（原始输出）

判据在 `tests/test_58_real_mmd_attribution.py`（7 条用例）。阈值**用实测写**（不拍脑袋）：

* `MAX_MID_ANGLE_DEG = 0.1`（实测 0.033669° ⇒ 约 3x 余量）；
* `MAX_ROT_COMPONENT_DIFF = 1e-3`（实测 1.270e-04 ⇒ 约 8x 余量）；
* `FLIPPED_MIN_ANGLE_DEG = 10.0`（互换块实测最大 72.606204°、最小 7.778049°）。

```
[t58] 帧 1..29 我们 vs MMD：最大测地角 0.033669°（帧 23）；最大旋转分量差 1.270e-04（帧 5）
ok  test_our_evaluation_matches_the_ingested_real_mmd
[t58] 反证（键 0/键 30 的 64 字节块对调，只动 80 个字节；sha ff9d72d4c9132479 -> 30ca26393159c8da）：
[t58]   互换后（左键归属）vs MMD：最大测地角 72.606204°（帧 10）；最大旋转分量差 8.915e-01（帧 7）；最小测地角 7.778049°
[t58]   判据（阈值 0.1000° / 1e-03）在互换后成立？ False
ok  test_swapping_the_two_blocks_turns_the_criterion_red
[t58] 输入一致性：帧 0/30 的世界矩阵逐位相同（测地角 0.000000000°）
ok  test_the_inputs_are_consistent_at_the_two_keys
[CENSUS] 骨骼级 8 份 / 1583 样本；顶点级 8 次
ok  test_the_census_and_the_reader_gate_agree
[t58] 入库：186 样本 / 6 骨 / 帧 0..30；provenance schema=mmdm.oracle.provenance/2；pin=single-leg-ik.pmx, two-key-attribution.vmd
ok  test_the_ingested_bytes_are_pinned_and_the_shape_is_v2
[INFO] 采集现场在场：oracle.jsonl / provenance.json 逐字节相同；provenance 无 ingest 块
ok  test_zero_edit_against_the_collected_site_when_present
Ran 7 tests ... OK
[SKIP-CENSUS] 跳过 0 条
```

正控与反证**共用同一个判据函数** `criterion_holds` ⇒ 「正控绿 / 反证红」判的是同一条规则，
不是两套说法。

## 换了哪些记账面（★ 既有期望文本：逐条 旧→新 + 为什么 ★）

入库一定要改这三处**计数钉子**（它们是「恰好相等」的断言，不改就红；不是为绿放宽）：

| 文件 | 旧 → 新 | 为什么 |
|---|---|---|
| `tests/test_28_clean_ik_truth_ingest.py` | `BONE_SAMPLES_AFTER_T48 = 7` → `BONE_SAMPLES_AFTER_T58 = 8`；`BONE_SAMPLE_ROWS_AFTER_T48 = 1397` → `BONE_SAMPLE_ROWS_AFTER_T58 = 1583` | collected_samples 多一条（186 样本）⇒ 7→8 / 1397→1583；**仍然断言恰好相等**（少记/多记/改一个数都红） |
| `tests/test_48_ingest_witnesses.py` | `BONE_SAMPLES_NOW 7→8`；`BONE_SAMPLE_ROWS_NOW 1397→1583` | 同上；`VERTEX_RUNS_NOW = 8` **未动**（下一份不是顶点级） |
| `tests/test_13_oracle_samples.py` | 新增 `T11_ATTRIBUTION_SAMPLES` 并 `expected.update(...)`；注释里「7 份」→「8 份」 | `test_collected_flag_does_not_imply_a_default_oracle` 断言 `recorded == expected`（**恰好相等**）；不加这一条就红 |

另有两处**注释/登记**（不是判据、不改阈值）：
* `tests/test_18_interp_curve_attribution.py` 那段 `RealOracleTest` 登记：把「替代物 = …那是后续单独的票」
  改成「★ 票 58 已把替代物入库并立起判据 ★ … 真证据在 `tests/test_58_real_mmd_attribution.py`；
  本文件上面的自造判据只判『我们按我们的规则算』，**不能**单独判定归属方向」。
  （旧文本说「今天谁判：没有了」—— 现在有了，留着就是错的。）
* `assets/oracle/status.json` 的 `reason`（旧：六份骨骼级 / **1242** 样本 / 七次顶点级）与新增的 `t58_ingest_note`：
  旧值连票 48 的 append-translate/sdef-skin 都没算进去（票 48 漏更），本轮一并改成 **八份 / 1583 / 八次顶点级**。
  `collected_samples` 新增一条 t11-two-key-attribution（含 `provenance_sha256` 与 186 样本的记账）。

**一条阈值都没有放宽**：既有的 `MAX_MID_ANGLE_DEG` 之类不涉及；新阈值全部按本轮实测写。

## 换机器模拟（仓库外）

把整棵工作树（`tests/` + `assets/` + `scripts/` + `build/mmdm.exe`，**没有** `.dsh/`）拷到
`D:/Koracan/tmp_t58_absence` 再跑（exe 的 mtime 刷新一次；见下）：

| 模块 | 结果 |
|---|---|
| `test_58_real_mmd_attribution.py` | 7 绿 / `[SKIP-CENSUS] 0` |
| `test_13_oracle_samples.py` | 8 绿 / 0 |
| `test_19_vertex_oracle_samples.py` | 7 绿 / 0 |
| `test_28_clean_ik_truth_ingest.py` | 13 绿 / 0 |
| `test_48_ingest_witnesses.py` | 13 绿 / 0 |
| `test_c3_append_translate.py` | 12 绿 / 0 |
| `test_14_sdef_real_spherical_deform.py` | 3 绿 / 0 |

仓库内窄跑（全绿、`[SKIP-CENSUS] 0`）：`test_58`、`test_13_oracle_samples`、`test_19_vertex_oracle_samples`、
`test_28_clean_ik_truth_ingest`、`test_48`、`test_c3`、`test_02`（80）、`test_ground_truth_location`（16）、
`test_27`（35）、`test_03_h2_window`（10）、`test_18`（2）、`test_14`（28）、`test_09_oracle_vertices`（7）、
`test_21`（4）、`test_55`（14）。GUI 相关模块按本机既有条件 skip（与本票无关）。

## 静默风险 / 偏差（逐条）

1. ★ 本支**不碰 `src/**`** ⇒ 窄跑用的是**主检出构建的 `mmdm.exe`**（sha256 `846596ec0da2c0a2…`，
   逐字节复制进工作树 `build/mmdm.exe`；复制后 mtime 变新 ⇒ 陈旧守卫放行）。
   **没有**用 `--allow-stale-binary`：守卫是**按 mtime** 判的，刷新一次即可；exe 与 master 构建逐字节相同，
   而本支没有改过任何构建输入。★ 全量由 tech lead 跑 ★。
2. ★ **`physics_reset=false`** ★：采集当时没记/没做「reset 物理 → 播到第 0 帧」（README §2.4 要求做）。
   不影响本判据：动作只驱动 `全ての親`（`parent=-1`、`ik=no`、不在任何 IK 链、不挂刚体），
   且帧 0/30 两侧姿态**逐位相同**、帧 1..29 只差浮点噪声 ⇒ 没有物理相位噪声。但按 ADR-0009，
   这份数据的**帧 0 不能当物理初始条件**用 —— 已写进 `status.json` 的 note 与 `test_58` 的 docstring。
3. `assets/oracle/provenance.template.json` **没有改**：它已经是 `/2`；本份只是**第一份真实的 /2 记账**。
4. 没有 merge/push；`.dsh/ground/`（共享）**只读**，没有写入；缺席模拟在仓库外副本上做。
5. 票 51 的登记表**没有回填指针**（边界：不许碰别人的票面）—— 指针信息在 #2 那一行与 `test_18` 的注释里。
