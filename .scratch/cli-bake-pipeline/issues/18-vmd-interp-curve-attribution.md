# 18: VMD 插值曲线的**归属** —— 区间的曲线属于右端点（目标键）

**What to build:** 求值取样时，区间 `(k0, k1)` 的四条插值曲线取自 **`k1`**（帧号最小的 `> 目标帧` 的那个键，即"目标键"），
**不是 `k0`（左端点）**。平移 X/Y/Z 三条曲线与旋转曲线都改。落点：`src/eval/motion_sampler.cpp` 的 `MotionSampler::sample`。

**Blocked by:** 09（H2/oracle 通路）、10（64 字节块**布局**）。本票**不含**票 10 的内容（见下"与票 10 的区别"）。

**Status:** done

## 结论（一句话）

我们取插值曲线的口径**错了一端**：用左端点键的曲线去描述这一段，而 MMD（与 mmd_tools）用的是右端点（目标键）的曲线。
在真实 MMD 的逐帧 oracle 下，`右ひじ` 的逐帧局部旋转误差从 **最大 78.4882° / 均值 7.7664°** 降到 **最大 0.0201° / 均值 0.0022°**（四个数量级）；
`センター` 的世界平移差从 **0.7270** 降到 **0.0003**。
**旋转插值本身没错（我们就是 slerp，MMD 也是 slerp）** —— 错的是"这一段用谁的曲线"。

## 证据链（三条独立）

### (a) 真实 MMD 的逐帧 oracle（主判据）
数据：`.dsh/ground/oracle/`（hutao.pmx + tok.vmd，MMD v9.32 x64 + MMDBridge 1.2.4，export_fps 30，帧 0..120，250 骨 × 121 帧）。
方法：从 oracle 的逐帧世界矩阵**反解**成该骨自己的局部旋转 `R(W_parent)^-1 · R(W_child)`，与 4 种组合逐帧比（锥角法，单位度）。

| 组合 | 右ひじ 均值 / 中位 / p90 / **最大** | 右腕 均值 / 最大 | 上半身3 均值 / 最大 |
|---|---|---|---|
| **左键曲线 + slerp（改前＝我们的实现）** | 7.7664 / 0.6075 / 29.4138 / **78.4882** | 2.0434 / 48.5861 | 0.1147 / 0.8791 |
| **右键曲线 + slerp（本票）** | **0.0022 / 0.0003 / 0.0083 / 0.0201** | **0.0015 / 0.0113** | **0.0006 / 0.0056** |
| 右键曲线 + 分量线性+归一化（Nlerp） | 0.3259 / 0.0007 / — / 3.6946 | 0.0578 / 1.0480 | 0.0049 / 0.0360 |
| 左键曲线 + Nlerp | 7.8857 / 0.6997 / 33.5373 / 82.1747 | 2.0941 / 49.6062 | 0.1189 / 0.8791 |

逐区间（右ひじ）也一致：`69→74`（键间 145.0°）左键均差 50.65° / 右键 0.011°；`95→101`（109.4°）35.85° → 0.004°；
只有两条键的曲线相同的区间（`30→55`、`101→117`）两种归属都给 0.000°。

⇒ 两条判决：**① 曲线归属＝右端点；② MMD 的旋转插值是 slerp（不是分量线性/Nlerp）**。
第 ② 条同时回答了票 06/plan §16 悬着的"slerp vs Nlerp"：**我们的 slerp 是对的**。

### (b) mmd_tools 的源码（外部读取器，独立于我们的代码）
`core/vmd/importer.py`：`for k, x, y, z, r0, r1, r2, r3 in zip(keyFrames, *fcurves, ...)` 里
`interp = k.interp; self.__setInterpolation(interp[idx : idx + 16 : 4], prev_kp, kp)` —— 用**当前（目标）键**的插值去设置 `prev → curr` 这一段的把手。
（`idx` 取 `(0, 16, 32)` + 48，与我们读侧的通道布局一致 —— 票 10 的成果保留。）

### (c) mmd_tools 同一处的注释（原文）
> MMD internally uses quaternions with Slerp interpolation (Quaternion + Slerp)
> Blender does NOT support Quaternion + Slerp combination, which is exactly what MMD uses
> … MMD Tools chooses to use Quaternion + Nlerp to prioritize quaternion accuracy over interpolation method.

⇒ 与 (a) 的 slerp 一侧吻合，并且解释了"Blender 侧与我们的分歧"到底是什么。

## 验收（改前 / 改后并排；全部用 oracle，不用我们自己的数字）

命令（`profile` 只在物理那份上加）：

```
mmdm dump_bones --model <hutao.pmx> --motion <tok.vmd> --start 0 --end 120 --output ours.jsonl
scripts/h2_compare.py --ours ours.jsonl --oracle .dsh/ground/oracle/oracle.jsonl --json h2.json
```

| 判别量（帧 0..120，vs 真实 oracle） | 改前 | 改后 |
|---|---|---|
| 右ひじ 局部旋转角 最大 / 均值 | **78.4882°** / 7.7664° | **0.0201°** / 0.0022° |
| 右腕 局部旋转角 最大 | 48.5861° | 0.0113° |
| 上半身3 局部旋转角 最大 | 0.8791° | 0.0056° |
| センター 世界平移 最大 | 0.7270 | **0.0003** |
| 右ひじ 世界平移 最大 | 2.0433 | 0.0203 |
| 右人指先 世界平移 最大 | 4.8516 | **0.0580** |
| 上半身 世界平移 最大 | 0.7270 | 0.0003 |
| 非 IK / 非物理刚体宿主骨（119 根）世界平移 中位 / p90 | 1.7315 / 4.2794 | **0.0373** / 4.0054 |
| 22 根付与子骨 世界平移 中位 / 最大 | 0.7715 / 2.6922 | **0.0006** / 0.6365 |

改后剩下的东西**不是插值差**：`>0.5` 的骨从 115 根降到 **19 根**，这 19 根全是物理链的**末端**
（`L_sway_7_*` / `R_sway_7_*` / `bkhair3_15_1` …：自己没有刚体、父骨是物理驱动骨）；
这份 dump **不带物理**而 oracle 带物理，所以它们的差是物理差（ 图 04 的那条链路）。
付与子骨里剩的两个 0.21–0.64（`ひざD` / `足首D`）是**腿部 IK** 的差（plan §12 已裁定 IK 链留宽），不是付与。

**H2（默认口径、旗舰路径，脚本 scripts/h2_compare.py，oracle 用真数据）改前 / 改后并排**：

| 判据 | 改前 | 改后 |
|---|---|---|
| amplitude（oracle/ours） | 1.00048 PASS | 0.999536 PASS |
| decay_tau | ours 侧 not_measurable（斜率 b=+0.3655≥0）FAIL | ours 侧 not_measurable（b=+0.2813≥0）FAIL |
| dominant_frequency | ours 0.908203 / oracle 0.292969，比 **0.322581 FAIL** | ours 0.292969 / oracle 0.292969，比 **1.000000 PASS** |
| 汇总 | rc=1，1 PASS / 2 FAIL | rc=1，**2 PASS / 1 FAIL** |

⇒ 两条要一起读：
1. **主频那条判据是被这个 bug 打红的**（0.32 → 1.00）；也就是说，改前"主频不同量级"不是物理问题，是插值差注入的伪高频。
2. `decay_tau` 在**两侧都不可测**（真实舞蹈动作按定义不停，包络不衰减）——这是 plan §19 记的 H1/H2 **适用域**问题，与本票无关。
   而 `amplitude` 全程 PASS / FAIL 都测不出这个 bug（见"记账 2"）。

## 反证（这条断言真的在测这件事）

把口径改回左键 = 用**改前的二进制**跑同一份新测试：

| 用例 | 改前二进制 | 改后二进制 |
|---|---|---|
| `test_rotation_uses_the_target_key_curve` | 实测 45.0000°（＝左键曲线值）**FAIL** | 实测 15.4757°（＝右键曲线值）ok |
| `test_translation_uses_the_target_key_curve` | 实测 5.0000（＝左键曲线值）**FAIL** | 实测 1.7195（＝右键曲线值）ok |
| `test_right_key_curve_matches_mmd_on_a_real_bone`（帧 0..60） | **45.7138°**（帧 14）**FAIL** | **0.0319°**（帧 0，浮点噪声量级）ok |

二进制 sha256：改前 `0220b7f515ad1f9d…`（`.dsh/h2real/before/mmdm_before.exe`，仓库外留档）；
改后 `3c11d5b6efe0ef2b…`（`build/mmdm.exe`）。

## 默认/线性曲线上的行为**逐位不变**

- `assets/fixtures/single-body-drop.vmd` 是**全默认曲线**（4 通道 × 2 键都是 20,20,107,107）：
  同一命令（帧 0..60）改前/改后 `dump_bones` 产物 **逐字节相同**（sha256 相同，最大元素差 0）。
- 其余 5 个样机（`chain-hang` / `append-chain` / `single-joint-pendulum` / `single-leg-ik` / `collision-pair`）
  的 VMD 带**非默认**曲线，按定义就该变：最大元素差 0.128–0.220。
- 真数据上同理：两条键的曲线相同的那些区间（右ひじ `30→55`、`101→117`）改前改后一致。

⚠️ 本票**没有**做到"线性曲线上逐位不变"的**全量**证明：样机的非默认曲线是按旧前提生成的，
真正干净的锚点是"两条键曲线相同 ⇒ 结果相同"，我按区间逐条核了右ひじ的三段（见上）。

## 影响面（**我没有改别人的测试**；按票号分组，标注 (a) 旧数字过期 / (b) 前提被修掉）

全量测试（`tests/run_all.py`，310 用例）：**改前 310 全绿；改后 304 绿 / 6 红**，6 条全在 `tests/test_04_eval.py`：

| 用例 | 改前阈值 → 改后实测 | 归类 |
|---|---|---|
| `OracleCrossCheckTest.test_append_chain_matches_saba` | ≤0.125 → 0.2401 | **(b)** 拿 saba 当 oracle，而 saba 在**非默认曲线**上读的不是同一份数据（plan §17 已裁定 saba 在此无效） |
| `OracleCrossCheckTest.test_chain_hang_matches_saba` | ≤0.04 → 0.1515 | **(b)** 同上 |
| `OracleCrossCheckTest.test_single_leg_ik_excludes_the_ik_chain` | ≤0.03 → 0.0662 | **(b)** 同上 |
| `OracleCrossCheckTest.test_single_leg_ik_fk_only_matches_saba` | ≤0.04 → 0.0776 | **(b)** 同上 |
| `AppendChainAnalyticTest.test_matches_hand_derived_analytic_solution` | ≤1e-4 → 0.01732 | **(b)** 手推解析解是按"左键归属"推的，必须按右键重推 |
| `AppendChainAnalyticTest.test_reader_keeps_z_and_rotation_bezier_x1` | ≤1e-4 → 0.09308 | **(b)** 名字说 reader，断言其实落在求值结果上，同上 |

这 6 条的共同根因值得单独记一笔：**样机的 VMD 曲线 + 手推解析解 + saba 基线，三者是在"左键归属"这个错误前提下一起造的**
——正是 plan §14 第 3 条（自己造的测试数据会把实现者的错误假设一起造进去）。修法应是"换 oracle（真实 MMD 或自造已知语义的输入）"，
**不是**放宽阈值。

其余票（我**没有**独立测量，按 plan §14 全部属于 (a) 需要重新锚定）：

- **票 09**：`assets/oracle/synthetic/chain-hang.dump_bones.jsonl` 被 sha256 钉住。实测（用 README 里记录的同一条命令
  `dump_bones --model chain-hang.pmx --motion chain-hang.vmd --start 0 --end 60`）：
  钉住值 `54cf2608…`（README 自己写明是 **t04 分支 393bb53 的构建产物**）在**改前就已经不匹配**
  ——当前代码（5c28264）改前产出 `285eed8b…`、改后 `c927da2f…`。
  plan §15.1 已要求票 10/11 之后重生成这份资产，本票是**第三个**理由（也是"表 B 该重跑了"的又一次提示）。
  注意：它是 `synthetic/control-*.jsonl` 这组合成对照的**生成基**，重生成会连带让那 6 份对照的解析模型参数保持不变而基线变
  ——需要一起重算，否则表 A/B 的期望值会对不上。我没有重生成它（不在本票边界，且 README 已明确"请重跑表 B"）。
- **票 06（bake）/ 07b（ABC）/ 08（manifest、H1）/ 12（键序）**：它们的产物或基线都以"求值结果"为输入，本票改了求值 ⇒ 需要重跑基线。
  我没有跑它们的端到端基线（不在本票边界），所以这里只声明"受影响"，不声明具体数字。
- **票 05（物理）**：物理的**驱动来源**（动画骨的世界矩阵）变了，所以物理产物也会变（(a)）。

## 记账（tech lead 要求的三条，只记不改）

1. **C1 帧 0 的口径**（真实 oracle 判定）：MMD 的帧 0 **不含**物理位移 —— 119 根物理驱动骨里
   **119/119** 的帧 0 世界位置更接近**动画姿态**（|O0−F0| 中位 0.2157）而不是**静置姿态**（|O0−R| 中位 2.9470）；
   而我们 **82/119** 更接近静置姿态（|P0−F0| 1.83 vs |P0−R| 0.56）。
   相位本身**一致**（shift 最小化逐帧差：稳态 30..120 中位 shift 0 = 0.4117 < −1 = 0.4396 < +1 = 0.5183；对照的动画骨也是 shift 0 最优），
   分歧集中在帧 0：我们帧 0 已含 2 个子步、且初值停在"刚体按建模位置初始化"。
   **建议（先记录、不实施）**：帧 0 从**动画姿态**起步（物理世界初始化时把刚体放到当前动画姿态而不是建模姿态），
   并把"帧 k 含帧 k 自己的子步"这条口径的适用域写到 CONTEXT/票面。
2. **H2 三条判据的"假安全感"与"哪条真的抓到了"**：改前 amplitude 比 = **1.00048（PASS）**，而同一根骨（右人指先）
   逐帧世界平移最大差 **4.8516 单位**（≈ 半个身位）⇒ **振幅判据对"单帧大错、整体幅度对"完全不敏感**，
   "H2 amplitude PASS" 不能当"求值正确"的证据。
   同一份数据里 **主频判据抓到了**（改前比 0.3226 FAIL → 改后 1.000000 PASS）；`decay_tau` 在两侧都不可测（适用域问题，§19）。
   ⇒ 三条判据的灵敏度差异应当写进判据说明（振幅：只测标量幅度；主频：对局部大错敏感；τ：只对会停的动作有意义）。
3. **plan §16 的归因被推翻**：§16 把 saba/Blender 与我们的分歧归因于"slerp vs Nlerp"。真值说是
   **曲线的归属**（左/右端点），而 slerp 一侧我们本来就是对的（Nlerp 的代价只有 0.33°/最大 3.69°，
   归属错一端的代价是 78.49°）。§16 的结论行需要改由 tech lead 自己改（我在本文件只提供数字）。

## 与票 10 的区别（别把票 10 的修复弄回去）

- **票 10**：64 字节块内部的**布局** —— 通道 `c` 的四个参数落在 `16c + {0,4,8,12}`（`src/io/vmd_reader.cpp::curve_of_block`）。
- **票 18（本票）**：**用哪个键的那条曲线** —— 区间右端点（`src/eval/motion_sampler.cpp`）。
两者都必须对；本票没有动 `src/io/**`。

## 顺带发现（只记账，未改）

- `src/io/README.md` 第 106 行写"实际控制点 = `(x/127, (107-y)/107)`，即 y 是反着存的"，
  但读侧（`curve_of_block` 直接取字节）与写侧（`put_bone_interpolation` 原样写字节）都**不**做这个反转，
  而且真值也支持"不反转"（本次 oracle 反解在"原值/127 + slerp + 右键"下误差 0.0022°）。
  按那句 README，默认曲线 (20,20,107,107) 会变成 (0.157, 0.813, 0.843, 0)（非线性），与"默认曲线＝线性"矛盾。**这句话与代码不符，建议单独核。**
- 我**没有**检验 bake 写出的 VMD 曲线字节能否被 MMD/mmd_tools 读回同样的形状（属于票 02/06 的边界）。

## 未证项

- 我只验到"局部旋转"与"世界平移"这两个判别量；**速度/频率类量**没有单独判（改后局部旋转已到浮点噪声量级，没有可测的余量）。
- 帧 0（无插值）的 0.0201–0.0319° 残差是 oracle 侧 float32 + 锥角法在小角度的病态放大，**我没有**把它归因到任何实现差异。
- `ひざD` / `足首D` 的 0.21–0.64 只归因到"腿部 IK 解算不同"，**没有**逐项拆解。
- "改后剩下的 19 根 >0.5 全是物理链末端"是**按骨名/刚体挂载关系**判断的，没有做逐骨的物理 A/B。

## Comments

- 分支 `t18-vmd-interp-curve`（worktree `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\h2real`），基线 `5c28264`（＝集成分支 HEAD）。
  实现改动只有两处：`src/eval/motion_sampler.cpp`（`k0.ix/iy/iz/irotation` → `k1.*`）+ 头文件的证据链注释。
- 验收命令（"文件不存在就 skip 并打印理由"的用例在仓库外数据缺失时不会变绿）：
  ```
  <python> tests/run_all.py --mmdm build/mmdm.exe --pattern test_18_*.py
  ```
  实测：改后 3/3 绿；把 `MMDM_EXE` 指向改前二进制则 3/3 红（数字见"反证"）。
- 纪律遵守：`.dsh/ground/**` 只读、没有任何真实数据拷进仓库（真值对照只在我自己的脚本与 skip 型用例里引用绝对路径，
  产物全部落在仓库外 `D:\Koracan\source\cpp\mikumikudream\.dsh\h2real\`）；没有为了"变绿"放宽任何阈值。
