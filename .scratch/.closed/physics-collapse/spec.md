# 物理崩坏（physics collapse）：关节链在动画起始姿态下解体

Status: open
Started: 2026-10-02

## 现象

窗口会话（真资产 `Tda式ミク・アペンド` + `.dsh/lamb/lamb-long.vmd`，206 根骨，
start=0 end=7191）在第 1339 帧的画面里，网格被拉出数十条贯穿视口的细长三角形——
用户报的「物理系统的严重崩坏」。该会话状态逐位可复现：
`TIMELINE-LIVE ... bone=866120cdf5818ed1 vertex=960d2261ca4d9c11 fingerprint=d7bc8ee5c2acc110`。

崩坏的对象是**被物理驱动的关节链**，不是蒙皮也不是求值：同一帧上被物理写回的尾巴骨
（`しっぽ２`..`しっぽ１２`）落在 y=-95..-221，而模型其余部分在 y≈+20。

## 已测事实（本次 recon，全部在 HEAD ca08541 上重跑过）

1. **两条约定的路径给出不同的物理**：
   - `physics_probe --model .dsh/tda/miku.pmx --frames 240`（**没有**姿态通道）
     → 同一条 `しっぽ` 链稳定：根 y 11.049→10.889，尾尖 y 0.530→-1.544（240 帧，下沉约 2 单位）。
   - `bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd --start 0 --end 120
     --physics on --profile stable --substeps 2 --ground-truth <jsonl>`（**有**姿态通道）
     → 第 120 帧 `しっぽ２` y=-91.16，`しっぽ１２` y=-219.95。
   - 窗口探针同帧同值：`--window-probe --window-op open-model:... --window-op open-motion:...
     --window-op frame:120 --window-op dump-bones:<jsonl>`。
2. **触发条件不是动作的幅度，而是「起始帧姿态 ≠ 静置」**：
   - 用 `.dsh/lamb/lamb-long.vmd` 的**第 0 帧键**拼成的「静止动作」（FK 输出与静置不同：
     206 根骨里 202 根与静置相差 >0.05 单位，最大 16.9）→ 第 120 帧 `しっぽ１２` y=-220.95。
   - 用**全零/单位四元数**拼成的「真·静置动作」（`dump_bones` 的输出与「无动作」逐字节相同，
     `diff -q` 无差异）→ 第 120 帧 `しっぽ１２` y=-0.96。**同一条链、同一份关节、同一个 profile。
3. **它随求解器容量变化，10 次迭代扛不住**（同一份静置化动作，0..120 帧，`しっぽ１２` 的 y）：

   | solver.iterations | split_impulse | しっぽ１２ y@120 |
   |---|---|---|
   | 10（stable.json） | false | -220.95 |
   | 100 | false | -24.01 |
   | 500 | false | -4.44 |
   | 10 | true | -218.65 |

4. **资产把这条链的平移锁死了**：`しっぽ１`..`しっぽ１３` 的 13 个关节全部是
   `type=spring-6dof`，`linear_lower_limit=(0,0,0)`、`linear_upper_limit=(0,0,0)`
   （零宽限位盒），`angular_stiffness=100..300`、`linear_stiffness=0`。
   关节 `しっぽ１` 连接刚体 79（`腰パーツ親_3`，`mode=follow-bone` ⇒ 运动学）与刚体 54
   （`しっぽ１`，`mode=physics`）。相邻两体实际分离了 50+ 单位。
   `しっぽ吊` 是例外：a=66 b=77，`linear ±200`、角限位 (0,0,0)。
5. **现有的真资产判据对这一崩坏是空转的**：`tests/test_65_physics_in_the_window.py` 的
   `RealAssetPreviewTest` 在第 120 帧只要求「物理开/关的最大骨间平移差 > 1.0 单位（余量 3 倍）」——
   尾巴飞出 220 单位正好让它**更绿**。它监视的东西出现之后没有重新问「这次它还能失败吗」。

## 现场（可复现命令）

```
# 有通道：崩坏
build/mmdm.exe bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd \
  --output-dir build/recon/bake-on --start 0 --end 120 --physics on --profile stable --substeps 2 \
  --ground-truth build/recon/gt-on.jsonl

# 无通道：稳定
build/mmdm.exe physics_probe --model .dsh/tda/miku.pmx --frames 240 --bones 0 \
  --output build/recon/pp-rest240.json

# 会话状态（截图那一帧）
build/mmdm_gui.exe --window-probe --window-op open-model:.dsh/tda/miku.pmx \
  --window-op open-motion:.dsh/lamb/lamb-long.vmd --window-op frame:1339 \
  --window-op dump-bones:build/recon/bones-on-1339.jsonl
```

## 验收口径（asset 是期望值的来源，不是我们的实现）

对模型的**每一个关节** J（连接刚体 A、B，限位盒 lo..hi），在第 0..120 帧的每一帧上，
B 在 A 的关节坐标系里的相对平移必须落在 `lo - tol .. hi + tol` 内。
`tol` 只允许写成「profile 允许的软约束余量」并写明取值理由。今天 `しっぽ` 违反它 200 单位。

第二条（用户可见的一条）：同一帧上「物理开」与「物理关」的骨位置差，不许有任何一根骨超过
一个由模型自身尺度导出的上界（例如整模静置包围盒对角线），今天尾巴超出两个数量级。

## 不在本 spec 里

- 不把结果对齐到真实 MikuMikuDance（ADR-0001）。判据只判「关节限位没有被违反」与「窗口/烘焙一致」。
- 不改 `profiles/stable.json` 来把迭代数抬上去当作修复：那只是把崩坏推后，
  而且会改掉所有既有逐位产物。

## 独立仪器（tech lead 自己写的，不属于仓库）

判据的期望值来自资产：对每个关节 J（连接刚体 A、B），用它自己的限位盒 lo..hi 判
「在 A 的关节坐标系里，B 相对 A 的平移有没有出去」。仪器把刚体变换按实现同一条公式
从骨的世界矩阵反推：`body_world(f) = bone_world(f) * inv(rest_bone) * mmd_transform(rb.origin, rb.orientation)`，
`frame_a = inv(bodyA(0)) * J_world`、`frame_b = inv(bodyB(0)) * J_world`。
`mode-2`（physics-and-bone）的刚体位置**无法**从骨的世界矩阵反推（那根骨保住的是 FK 位置），
所以只有不含 mode-2 体的那 34 个关节是可精确测量的子集。基线（`.dsh/tda/miku.pmx`）：

| 现场 | 可精确测量的子集里最差的一个 |
|---|---|
| `.dsh/lamb/lamb-long.vmd`，0..120 帧 | `しっぽ２` **102.49 单位** @frame 101 |
| 同上，0..1339 帧 | `しっぽ２` **140.44 单位** @frame 150 |
| 帧 0 键全零化的等价静置动作，0..120 帧 | `しっぽ３` **0.31 单位** @frame 10 |

第二行与第三行相差三个数量级，所以「软约束余量」这一项写成 1.0 单位是有 3 倍余量、且离崩坏 100 倍的判据。

## 更正：本文件上面那份仪器的基线数字是**错的**，已作废

上面那张表（102.49 / 140.44 / 0.31）是用**旧实现的 frame 口径**算的：
`frame = inverse(刚体建世界那一刻的世界变换) * J`，其中 `J` 是**静置**的关节世界点。
把两个 frame 都钉在那一个世界点上，得到的量是

    t_joint(f) = R_fa^T · ( t_rel(f) + R_rel(f) · t_fb − t_fa )

—— `t_rel` 是两体的真实相对平移，而 `R_rel(f)·t_fb` 这一项把**相对转角**乘上一条**常力臂**。
零宽限位盒只约束 `t_rel`；上面的表把 `R_rel·t_fb` 也算成了「越界」，
所以它给的是「这一对相对 J 转了多少」，不是「关节盒被违反了多少」。
修好的引擎用的是资产口径（`frame = inverse(刚体静置变换) * J_rest`），上面那张表对它没有意义。

**与 frame 口径完全无关的正确量**（不用任何关节 frame，只在 A 自己的坐标系里看两体的相对平移）：

| 现场（真资产，34 个不含 mode-2 体的关节） | 最差 \|相对平移变化\| | 最差 \|两点间距变化\| |
|---|---|---|
| lamb-long 0..120，**修前** | `しっぽ２` **136.88 单位** @f152 | 135.93 |
| lamb-long 0..120，**修后** | `右腰ベルト６` **0.4994 单位** @f11 | 0.2118 |
| 等价静置动作 0..120，修前 | `左腰ベルト６` 0.4956 | 0.2437 |
| 等价静置动作 0..120，修后 | `左腰ベルト６` 0.4944 | 0.2433 |

读数：**修后那条路径的最差 0.4994 与「从来没崩过」的静置起始路径 0.4956 只差 1%**，
而修前是 136.88 —— 274 倍。判据的余量写成 **1.0 单位**（2 倍余量，离崩坏 274 倍）是有依据的。

mode-2（physics-and-bone）的刚体位置**不在产物里**（`end_frame` 只写它的旋转、骨保住的是求值发布的
FK 位置），所以 69 个关节里只有 34 个能用这条量精确测量；另外 35 个要判**角限位盒**
（骨里写的正是物理旋转）。这不是放宽容差，是这条量在 mode-2 上无定义。


## 第二份缺陷（票 05）：崩坏修好之后露出来的那个

票 03 的第二轮把 mode-2 关节接上**角限位盒**之后发现：真资产 + lamb 0..120 帧上，
35 个含 mode-2 刚体的关节里 **354/4235 个样本越界**，最坏 **75.053 度 @`左髪４`**，
那个关节的扭转轴只允许 −5..+10 度（实测 80~85 度）。修前是同一条的 178.344 度 ——
**不是修复引入的回归，是修复之后仍然存在的问题**。

我用与欧拉分解无关的量（两体的相对旋转角）独立确认过：lamb 起始最差 107 度 @`左髪４`，
等价静置起始的对照只有 28.4 度。候根因见票 05。

它的用户可见面是**髪 / ネクタイ 这些 mode-2 链的扭转不对**，不是本 spec 一开始追的那个崩坏 ——
所以它单独成票，不挡票 02/03 的交付。
