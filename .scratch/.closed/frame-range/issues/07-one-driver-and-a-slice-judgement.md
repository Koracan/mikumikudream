# 07: 一条驱动器，一条切片判据

**What to build:** 把逐帧的求值、推物理、写键抽成一条驱动器，导出预览的世界行走与烘焙都调它；烘焙的输入改成就地取内存里的动作值，不再先把值重新编码成 VMD 再读回来。立一条判据兜住烘焙与导出预览的同一段：同一档物理参数、同一帧，产物里那一帧的骨键塌陷回去等于导出预览那一帧的姿态。

**Blocked by:** 06

**Status:** resolved

- [x] 判据在三个夹具上绿，其中一个的左界在最大有键帧之内
- [x] 烘焙不再把动作重新编码成 VMD 当输入；产物仍能被导入回会话并播放
- [x] 导出算子仍然立刻返回并逐帧报进度，烘焙仍活在自己的线程里，界面不卡
- [x] 判据红时能指出是烘焙那一侧还是导出预览那一侧偏了

## Answer

已实现并合并到 main（`af548d24`，合并提交 `…` 之后接 `…`）。判据：`tests/test_88_the_bake_and_the_export_preview_agree_on_a_frame.py`（7 例）。

改了什么：`src/physics/physics_driver.h` 的 `drive_physics` 换成唯一的 `walk_the_frames`（一帧怎么走、步长与子步怎么算、写窗口怎么切都在这里：三个回调是"放这一帧的姿态 / 走完一帧 / 留下这一帧"）；`operators/world.cpp` 的导出预览行走与 `bake/engine.cpp` 的烘焙都只调它；求值器（`SkeletonEvaluator`）不再自己持 stepper、不再自己推世界，于是"两条行走"变成一条；`BakeRequest` 直接带 `MotionValue`，临时 `model-motion.vmd` 与 `reproduce_motion` 回读那条路删除；起跑答复的 `motion_bytes`/`motion_sha256` 换成 `motion_identity`/`motion_keys`；ADR 0021 补一句射程（烘焙在自己线程里自建一份世界、烘完即弃，不在这条否掉的范围里）。

四条判据：

1. 三个夹具（single-joint-pendulum 窗口 50..100，左界落在最大有键帧 100 之内；chain-hang 0..60；append-physics-host 0..30）上，产物那一帧塌陷回去与导出预览同一帧逐骨同值，最宽差 2.1e-07 / 1.5e-07 / 4.8e-07（容差 1e-5），并带一条"该夹具这一帧物理确实动过"的自检，防止拿恒等当绿
2. 烘焙不再重编码 VMD（结构上那条路已不存在）；产物能导入回会话并逐帧播放
3. 导出算子立刻返回（实测 2.5 ms，running=true finished=false），逐帧报进度
4. 红时答案点名是哪一侧：两侧摘要、帧号、骨名、两侧世界位置、最宽差与归因句；四条反证各自红

独立复核（主检出，single-joint-pendulum，导出预览 export 档、窗口 50..100、第 60 帧）：产物装回（profile=none，先在 0 帧导入）与导出预览逐骨比，最宽差 0.0（16 个矩阵元逐个相等）；把同一产物放到第 30 帧比，最宽差 0.302（说明这条比较是有分辨力的）。进度读数 frames=101、frame_first=1、frame_last=101、frame_total=101、per_frame=true、monotone=true；产物与同名清单都落地。

取舍：红证在"改前那一版"上是绿的——旧结构里烘焙那份世界本来就只由求值器内部走一遍，所以这条判据是护栏而不是变化探测器（另做了产品级红证：把写回交还去掉，判据红两条并点名"烘焙侧留成动画姿态"）。求值器原来的 `eval.physics_not_advanced` 警告随"求值器不推世界"一起消失。
