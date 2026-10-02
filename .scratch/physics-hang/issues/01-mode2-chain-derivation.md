# 01 修复：mode-2 的骨必须从「物理旋转后的父链」求位置

Status: ready-for-agent
Type: task
Blocked by: —
Owner: 实现分支 impl/hang-fix（工作树 .dsh/wt/hang-fix）

## 目标

让 .scratch/physics-hang/spec.md 的验收口径成立：髪 / ﾈｸﾀｲ 这类 **mode 2 (physics-and-bone)** 链，
在静态弯腰姿态下**真的被物理带着下垂**，而不是「位置冻结在本帧 FK、只有旋转在抖」。

机制（spec 里那份测量 + saba 对照）：mode 2 的骨，位置应来自骨骼层级（父骨的世界变换 乘 自己的动画局部平移），
其中父骨的世界变换**已经包含父骨的物理旋转**；旋转来自物理刚体。实现在
skeleton_evaluator.cpp 的 apply_physics_pose 把 mode-2 的骨当成「绝对世界姿态」钉住了，
于是子骨拿不到父骨的物理旋转。

## 先做测量，再做修复（顺序不许反）

1. 在**今天这棵树**上复现 spec 的第 1 条与第 3 条（位置差恰好 0、左髪链第一节 116.4 度），把原始输出贴进回报。
2. 改完之后重跑同一条命令，把「从多少变到多少」贴出来。
3. 不许用「加迭代 / 加子步 / 改 profile」当修复。

## 边界

- 允许改 src/physics/**、src/eval/**、src/core/**；profiles/*.json 只在给出独立理由时才动。
- **不许**改 tests/**、assets/fixtures/**、src/fixtures/**、tools/**、.scratch/**、docs/**。
  判据由票 02（impl/hang-guard）拥有，你可以**只读**地把它的用例取来跑，但不许提交它。
- 逐位承诺：physics_probe --model .dsh/tda/miku.pmx --frames 240 --bones 0、6 个 --synthetic、
  physics_selftest 各有摘要；凡变了的逐条摊开说（旧值 / 新值 / 为什么必须变 / 有没有判据钉住它）。
- 报告里必须回答：PhysicsRunReport.bones（步进器自己的报告，physics_probe 读它）与求值器的
  BonePose（窗口 / dump_bones / bake --ground-truth 读它）在修完之后**是不是同一份**；
  若仍不同，说清哪一份是用户看见的、差在哪、为什么不修（这是「两个真相」的申报口，不是可选项）。

## 验收（本票）

1. mise run build 绿；
   窄跑绿：tests/test_05_physics.py、tests/test_30_deform_after_physics_frame_order.py、
   tests/test_65_physics_in_the_window.py、tests/test_72_joint_limit_guard.py、
   tests/test_73_mode2_angular_guard.py，贴模块级结果。
2. 真资产 + bow.vmd 0..120：髪/ﾈｸﾀｲ 的**位置**必须真的动（今天恰好 0），
   且稳态下链下垂（不管票 02 的阈值怎么定，都要给出**今天 vs 修后**的两列数）。
3. mode-1 链（しっぽ / 腰ベルト）与「物理关」那一跑不许被弄坏；控制了臂变化就说明改错了地方。
4. 提交（分支与 sha 回报），并列出你没做干净的地方。
