# 04: 形变骨架求值：动画 → 付与 → IK

**What to build:** 让形变骨架按 MMD 的规则动起来，并能把逐帧结果导出供比对。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] 求值顺序固定为：动画 → 付与/付与親 → IK → 物理 → 蒙皮
- [ ] 尊重骨骼的变形层级与「物理之后变形」标记
- [ ] 付与链样机的骨骼世界矩阵随关键帧变化，且与解析解一致
- [ ] 单腿 IK 样机：末端到达目标位置
- [ ] IK 的迭代次数与轴限制取自模型：改动模型里的限位，求值结果跟着变
- [ ] dump-bones 算子输出逐帧骨骼世界矩阵，格式可被脚本消费

### reanchor-after-t18：票 18 把曲线归属改成右端点后，本票的测试怎么重锚（2026-09-28）

**分支** `reanchor-after-t18`（worktree `.dsh/wt/reanchor`），基线 = 集成分支 `77971d0`
（＝票 18 的合并提交 `3df164b` + chores E1/E2；派单里写的基线是 `3df164b`，我取了当时的集成 tip）。

**本票的 6 条红全部是 (b) 类「前提被修掉」**：期望值（saba 基线、手推解析解）是在
「区间 `(k0,k1)` 的插值曲线属于**左端点键** `k0`」这个**错误前提**下造的。票 18 把归属改成
**右端点（目标键 `k1`）**（真实 MMD oracle：右ひじ 逐帧最大 78.4882° → 0.0201°），前提死了，数字跟着死。

| 用例 | 类 | 做了什么 | 为什么 | 还能红吗 / 怎么证 |
|---|---|---|---|---|
| `AppendChainAnalyticTest.test_matches_hand_derived_analytic_solution` | (b) | 手推解析解**按右键归属重推**（`sample_bone_track` 加 `side=`，默认取 `k1`），容差 1e-4 **不动** | 期望值建在左键前提上，重推是唯一诚实的修法 | 能。用例里现算**左键归属**的同一份解：实测差 0.1321（断言 > 1e-3）⇒ 实现若退回左键立刻红。重推后残差 1.99e-07 |
| `AppendChainAnalyticTest.test_reader_keeps_z_and_rotation_bezier_x1` | (b) | **改名**为 `test_evaluation_matches_the_right_key_curves_in_the_real_block_layout`，两件事分别钉住 + 两条反证 | 名字说的是 reader，断言其实落在**求值结果**上；且期望值建在左键前提上 | 能，两条都能：① 左键归属的解差 > 1e-3（实测 0.0931）；② 转置读法（nanoem/saba 那套）的解也必须差 > 1e-3。另先断言前提非空（右端点的 Z/旋转曲线非默认、两端不同） |
| `OracleCrossCheckTest.test_append_chain_matches_saba` | (b) | **换输入**：64 字节插值块换成"两种读法同解"的 `dual_read_block`，全区间 0..20 逐样本比，容差 **1e-4**（旧断言 0.125）；原封动作作**负控** | §17：saba 在"非默认曲线 + 左键归属"上读的不是同一份数据（同一输入票 18 后差 0.2401）——**不许**把上界改大，只能换到它读得对的输入 | 能：负控断言"原封动作上 saba 必须差得远"（实测 0.2401 > 1e-3），比对本身由 `compare_bone_dumps.py --tol` 判定（plan §12 已证它会 FAIL） |
| `OracleCrossCheckTest.test_chain_hang_matches_saba` | (b) | 同上；全区间 0..60（61×7 样本），负控实测 0.1515 | 同上 | 同上 |
| `OracleCrossCheckTest.test_single_leg_ik_fk_only_matches_saba` | (b) | 同上（0..14，saba `--no-ik`，15×6 样本），负控实测 0.0582 | 同上 | 同上 |
| `OracleCrossCheckTest.test_single_leg_ik_excludes_the_ik_chain` | (b) | 同上（15..29，排除 IK 链 4 根骨，15×2 样本），负控实测 0.0662 | 同上 | 同上 |

**顺带发现（要单独看一眼）**：plan §17 与票 12 票面把 saba 的适用域概括成
「只有**线性/默认曲线**的动作才有效」——**这句话不成立**。实测：把 append-chain / chain-hang 的曲线
**全部换成默认曲线**（其余逐字节不动）后，saba 仍差 **0.1139 / 0.0363**；原因是默认块
`(20,20,107,107)` 里平移 Z 与旋转的 x1 位正好是**填充字节**，saba 照样读成 0。
真正的条件是「插值不被求值（每帧都有键）」或「两种读法同解」。
票 12 那张表里的 `0/（样本数按政策移除）超差 / （读数按政策移除）` 其实是 **Blender** 对照的数字，被转记到 saba 名下了。
这两点已写进 `tests/test_04_eval.py` 的 `SABA_INTERPOLATION_NOTE` 与 `assets/oracle/README.md`。

**新增**：`DualReadBlockTest`（3 条，不依赖 saba、也不依赖 mmdm）证明那份"同解输入"的前提成立、
普通块两种读法确实不同、且换输入只动了插值块。

**实测**：`tests/run_all.py --pattern test_04_eval.py` → `Ran 42 tests` / `OK` / RC=0。
**没有**改任何 `src/**`；4 条 saba 比对的容差是**收紧**（0.03~0.125 → 1e-4），不是放宽。
