# 05 test_74 的「产物含物理」判据要重新锚：位置键的最坏差 > 1.0 是钉在人工产物上的

Status: ready-for-agent
Type: task
Blocked by: —
Owner: 判据分支 impl/hang-guard（工作树 .dsh/wt/hang-guard）

## 事实（tech lead 在合并后的 master c7b0b67 上跑快档得到的，唯一一条红）

`tests/test_74_mmd_tools_replay.py::MmdToolsReplayTest.test_the_replayed_product_really_carries_physics`
的四条断言里，只有第三条红：

| 断言 | 修前（base） | 修后（合并后 master） |
|---|---|---|
| moved_rot >= 100 | 1980 | 2046 ✓ |
| moved_pos >= 100 | （通过） | 1314 ✓ |
| len(bones) >= 20 | 通过 | 通过 ✓ |
| **worst_pos > 1.0** | **5.62 @ (f26, しっぽ１３, mode 2)** | **0.409 @ (f29, しっぽ２, mode 1)** ✗ |
| mmd_tools 重放保真（<= tol） | 通过 | 通过 ✓ |

## 裁定（tech lead）

那 5.62 是**票 01 移除掉的那条人工产物的量**：旧实现把 mode-2 骨的「绝对世界姿态」（FK 位置 + 物理旋转）
烘成了子骨的**局部平移**键 —— 于是父骨的物理旋转被折进孩子的位置键里。票 03 的真 MMD 采集逐字判定：
mode-2 的位置 = 父骨(物理)世界 乘 自己的**局部偏移**，那个局部偏移就是动画的（残差 <=4.4e-06 / 34 根）。
所以修后 mode-2 的位置键**本来就不该**带物理，物理该落在**旋转键**（2046 个）与 mode-1 链的位置键（最坏 0.409）上；
第三条断言是钉在人工产物上的，不许为了让旧数字变绿而放宽实现。

## 要求

把这条判据**重新锚成形状**（不是把 1.0 改小）：

1. 「含物理」这件事要有两条形状不同的轴：**旋转键**（物理落在那里）与**位置键**（物理只在 mode-1 的链上落）；
   至少要点名「动的那些位置键属于哪一类刚体」，并写明理由（引用票 03 的采集与 .scratch/physics-hang/spec.md）。
2. 保留 mmd_tools 重放保真那一条（它才是「产物是不是等价于所见」的判据），保留反证用例
   （`test_a_corrupted_frame_of_the_product_turns_the_replay_red`）。
3. 反证三问照答；必须证明这条新判据在**产物真的不含物理**时会红（例如把 --physics off 的产物当成被判对象，
   或把产物的旋转键清零），而不是只证明它在今天绿。
4. 边界照旧：只写 tests/**、assets/fixtures/**、src/fixtures/**、tools/**；**不许**改 src/**（产品）。
5. 只跑 `--pattern "test_74*.py"` 到绿，再在合并后的 master 上跑一次快档，确认**没有别的模块被拖红**。

## 验收

- 修后 master 的快档里 test_74 绿、整套只剩「与本次无关的环境性红」（tech lead 的环境里修后快档是 1678 通过 / 1 失败 —— 那一条就是你这条）；
- 贴：新判据在 base 二进制（合并前）与修后二进制上的两次原始输出、控制臂（不含物理的产物）红的那一次；
- 提交并回报分支与 sha。
