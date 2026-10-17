# T11 证据：隐式地面（世界里有、任何 PMX 里都没有）

本文件是 T11 的**逐条**证据与重锚理由。说法（ADR 修订）由收尾的 T08 第 3 部分统一写，这里只放实测。

## 1. 产物（字节墙）

* 改动前（控制组，同一棵树、master 起点构建的 exe）：`[CHECK] 比较 17 条产物，0 条不同`
  （exe sha256 214ab9779dcd）。
* 改动后：`[CHECK] 比较 17 条产物，14 条不同；exe sha256 db74bdc6edef`。
* 新基线：`.dsh/tmp/bytewall-t11.txt`（`[RECORD] ...（13 条用例）`，label "T11 ground"）。
  `bytewall/baseline-post-fix.txt` 与 `record.py` 一个字没动。

不变的 3 条 = 物理关的两条 dump（`profile=none`）与 `selftest` stdout。

### 逐条：哪几条动了、为什么

| 产物 | 为什么该变 |
| --- | --- |
| `probe/synthetic:collision-demo` | 两个球（掩码 0x0002）从 y=1 掉到半径高度就停：p1.y **-6181.411620 -> 0.200000** |
| `probe/synthetic:three-modes` / `clamp` / `extremes` | 它们的刚体本来就停在**样机自己的地面盒**（顶面正好 y=0）上，现在同时坐在 y=0 的平面上：逐帧最大位移 1.4e-02（clamp#1）/ 4.7e-03（three-modes#2,#3）/ 1.2e-05（extremes#1） |
| `probe/synthetic:chain-clean` / `pendulum-static` | 刚体轨迹**逐位不变**（链路最低 0.445443、摆锤 1.498557，都够不到平面）—— 这两条只因为新增的 `implicit_ground` 字段而变 |
| `dump/fixture-pendulum/profile=stable` + `bake/fixture-pendulum/stable`（3 个文件） | 单摆样机的棒落地：骨 '棒' 的 y 从 -0.416736（一直往下掉）变成 -0.001223（停住）。164 行里 38 行不同、最坏 |Δm| 1.00438964 @帧 40 |
| `dump/real-miku-bow/profile=stable` + `bake/real-miku-bow/stable`（3 个文件） | 真资产 Miku 的尾巴被托住：骨 'しっぽ１３' 的 y 从 -1.511697 变成 +0.192553。24926 行里 3509 行不同（14.08%）、29 根骨动过、最坏 |Δm| 2.74514199 @しっぽ１３ 帧 29 |
| `bake/real-miku-bow/stable` 的 manifest | 除产物 sha256 外，可行性（只报不判）也跟着动：angular violating 17 -> 18、worst 0.148604551 -> 0.398351956（最坏关节 アホ毛２ -> **しっぽ吊**）、translation worst 0.228618166 -> 0.180716805 |

"不该动的也动了"这一条：预测是「加一个 body 会改 broadphase/求解顺序，可能连没接触的刚体也变」。
实测**不成立**：chain-clean 与 pendulum-static 的刚体逐帧位置/旋转/速度**逐位相同**（把新增的
`implicit_ground` 字段摘掉之后，两个 JSON 只剩 profile 那一栏的差异，而那一栏是测量时环境变量不同造成的）。
动了的那几条都能用「地面真的碰到了」解释（球落地、盒顶面与平面重合的那三批、棒与尾巴落地）。

## 2. 判据（tests/test_77_physics_invariants.py）

* `TheImplicitGroundIsNamedAndCatchesTest`：被点名 / 会停 / 不许穿透 / 掩码排除不了它 / 合成场景长跑闸门。
* `TheRealAssetNeverDropsBelowThePlaneTest`：真资产 Miku 300 帧，任何模式 1/2 刚体 y >= -ε。
* ε = 0.05 单位（≈4 毫米）的理由：实测穿透是 0（静止刚体正正停在半径高度上），0.05 是一次 60Hz
  自由落体位移（98 单位/秒²、dt=1/(30*2) ⇒ 0.0136）的 3.7 倍，也是最小刚体半径 0.2 的四分之一；
  而掉穿是这个数的几十倍（collision-demo 240 帧沉 6181 单位）。
* 实测：collision-demo 两个球 min y = 0.200000（形状半径）、真资产最坏 min y = 0.200000（しっぽ１３）。

### 红臂 A：把地面**加进过滤器**（`ground_filter->ground = nullptr`，其余不动）

```
FAIL: test_a_body_whose_mask_excludes_the_ground_still_lands_on_it
AssertionError: -6181.41162 not greater than or equal to -0.05 : 刚体 #0 掉穿了 y=0 平面（min y = -6181.411620，ε = 0.050）：地面没接住它
FAIL: test_no_synthetic_scene_drops_a_mode_1_or_2_body_below_the_plane
AssertionError: -6181.41162 not greater than or equal to -0.05 : collision-demo：模式 1/2 的刚体掉到 y=0 平面以下（ε = 0.050）
FAIL: test_the_world_s_ground_is_named_on_both_sides
AssertionError: False is not true : {'present': True, ..., 'filter_exempt': False, 'collision_group': 2, 'collision_mask': -3}
Ran 6 tests in 2.051s -- FAILED (failures=3)
```

真资产那两条**仍然绿**（尾巴那一对的组/掩码不需要豁免）⇒ 这一改动只动了「掩码把地面排除」的那一样。

### 红臂 B：把地面那一段整段去掉（`no_ground_red_arm()` 直接返回 true）

```
FAIL: test_a_body_whose_mask_excludes_the_ground_still_lands_on_it   （min y = -6181.411620）
FAIL: test_no_synthetic_scene_drops_a_mode_1_or_2_body_below_the_plane（collision-demo -6181.41162）
FAIL: test_the_world_s_ground_is_named_on_both_sides                 （present = False）
FAIL: test_every_mode_1_or_2_body_stays_above_the_plane              （刚体 #64 'しっぽ１１' min y = -0.562307）
Ran 6 tests in 2.099s -- FAILED (failures=4)
```

两条红臂都**还原后转绿**（`git checkout` + 重建 + 同一命令：`Ran 6 tests ... OK`）。

## 3. 既存判据的重锚（逐条 + 为什么它该变）

| 判据 | 重锚 | 为什么 |
| --- | --- | --- |
| test_05_physics 自由落体 | 实例抬 +200 | 地面让球 0.13 秒落地（实测末帧速率 3.57627869e-07）⇒ 量不到自由落体；抬起来后 192.060699，与加地面之前**逐位相同** |
| test_05_physics 球停住 | 静止速度界 1e-4 -> 1e-3 | 样机自己的地面盒顶面正好也在 y=0，球坐在两张重合的面上：实测 3.16476618e-04（位置本身不动，末 30 帧 y 极差 0） |
| test_05_physics 跨实例 | 对称速度界 1e-6 -> 1e-5 | 地面接触的求解顺序留下 2.15000001e-06 |
| test_05_profile 重力 | 自由落体臂抬 +200 | 同上（实测 192.060699） |
| test_05_profile additional_damping | 实例抬 +0.5，停住位置 0.2 -> 0.7 | 要一个**单一面**的接触才量得到"阻尼把残差压下去"：抬起来后 on 2.86617101e-05 < off 1.28799604e-04（与加地面之前逐位相同）；两张重合面时是 2.65e-04 对 1.06e-04，方向反了 |
| test_06_bake 单摆 | 峰值判成"早期摆动峰（帧 6，1.14193）**或**落地那一段（帧 23 起，末帧 1.4982）" | 棒现在落地：帧 0..22 与没有地面那一跑**逐位相同**，从第 23 帧起地面接触把它托住 |
| test_11 姿态通道 | 最远的骨/帧 リンク3@29 -> リンク4@24（0.652913451） | 最低那一节被地面托住 |
| test_72 样机 posed 臂 | 该臂单独用 6.0（其余臂仍 1.0） | 起始姿态把整条链绕 X 转 180 度 ⇒ 四颗刚体都在 y<0，地面把它们托住：盒 1.846 / 分离量 4.218（没有地面时 0.530 / 0.085）；崩坏那一跑 61.556 / 62.6065 ⇒ 离解体还有 10 倍 |
| test_73 静置控制臂 | 0 越界 -> 预算 130 个样本 / 最坏 25 度 | 地面托住尾巴：121/4235 个样本、最坏 22.838 度 @しっぽ吊（没有地面时 0 / 3.609 度）；崩坏那一跑 267/3535、96.215 度 |
| test_73 稳态对照 | 松弛度 0 -> 8 个样本 | 地面把两条臂推到 112 / 107，预滚的效应只剩 5 个样本（0.13%） |
| test_77 mode-2 围栏 | 预算 7.0 -> 5.0 + 四个实测数 | 读数整体变小（基线 3.66832726 -> 2.90830526 @左髪８）；7.0 那条线今天越不过去（迭代 1 只有 6.32947324）⇒ 失去分辨力 |

## 4. 是否改变已有产物语义

**是。** 凡是会垂到 y<0 的刚体（真资产 Miku 的尾巴、单摆样机的棒、chain-pinned 的链、collision-demo
的球）现在都会被地面托住；物理关的那些产物逐字节不变。说法由 T08 第 3 部分统一写。
