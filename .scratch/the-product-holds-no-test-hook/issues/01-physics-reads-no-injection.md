# 01: 物理层不再读注入

**Status:** ready-for-agent

`src/physics/bullet_physics_stepper_assembly.cpp` 里那六条：`$MMDM_PHYSICS_ALL_BONES`、`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT`、`$MMDM_PHYSICS_EAGER_REPORT`、`$MMDM_PHYSICS_NO_GROUND`、`$MMDM_PHYSICS_NO_POSE_SEED`、`$MMDM_PHYSICS_STUCK_BONE_ACCESS`（还有 `$MMDM_PHYSICS_EAGER_BONE_REPORT` 若在别的文件里）。连同它们打的那几行 `[WARN] … TEST INJECTION …` 与分支一起删掉。

## 要做的

1. 删产品站点：读环境变量那几处、注入分支、警告行。产品行为回到"只有一条路"。
2. 删判据里指着它们变红的臂：`test_314`、`test_315`、`test_359`、`test_360`、`test_363`、`test_364` 与物理族（`test_01`、`test_06`、`test_07`、`test_10`、`test_11` 那几族的注入臂）。正面读数一格不许改。
3. 若某条判据**唯一**的反证就是那条注入：换成"把读数在内存里改坏"那一档（`[Txxx] X: doctored` 这种），或者删掉那条臂并在 Report 里写清它判不了什么。
4. 跑过之后再 grep 一遍，确认 `src/physics/` 与 `tests/` 里这两个字符串都没有了：`TEST INJECTION`、以及那七个名字。

## 验收

`mise run build` 绿；物理族全部判据绿（`test_01*`、`test_06*`、`test_07*`、`test_10*`、`test_11*`、`test_314*`、`test_315*`、`test_359*`、`test_360*`、`test_363*`、`test_364*`，以及探针与烘焙带物理的那几族）；`mise run lint` 绿。

## 判不了什么

写清哪些臂因为删掉注入而消失、它们原来拦的是什么、现在由谁拦（或没人拦）。
