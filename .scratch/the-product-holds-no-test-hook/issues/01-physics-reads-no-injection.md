# 01: 物理层不再读注入

**Status:** ready-for-agent

`src/physics/bullet_physics_stepper_assembly.cpp` 里那六条：`$MMDM_PHYSICS_ALL_BONES`、`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT`、`$MMDM_PHYSICS_EAGER_REPORT`、`$MMDM_PHYSICS_NO_GROUND`、`$MMDM_PHYSICS_NO_POSE_SEED`、`$MMDM_PHYSICS_STUCK_BONE_ACCESS`（还有 `$MMDM_PHYSICS_EAGER_BONE_REPORT` 若在别的文件里）。连同它们打的那几行 `[WARN] … TEST INJECTION …` 与分支一起删掉。

## 要做的

删的只是**错误逻辑分支**（用户定的）：读那个变量的代码、它分出去的那条路、`[WARN] … TEST INJECTION …` 那一行，以及判据里指着它变红的臂。

按名字看，这一片里属于“错误逻辑”的：`$MMDM_PHYSICS_ALL_BONES`（把每根骨都当宿主骨）、`$MMDM_PHYSICS_EAGER_BOX_SNAPSHOT`、`$MMDM_PHYSICS_EAGER_REPORT`、`$MMDM_PHYSICS_EAGER_BONE_REPORT`、`$MMDM_PHYSICS_STUCK_BONE_ACCESS`。

两条要先判再动（判完写进 Report）：`$MMDM_PHYSICS_NO_GROUND` 与 `$MMDM_PHYSICS_NO_POSE_SEED` —— 它们看起来是“把世界的一部拿掉”（模拟一个更简单的世界），而不是“把产品逻辑写错”；若它们只是取读数/造样机用的环境模拟，就留下并写理由。

判据侧：指着上面那四条变红的臂全部删掉（`test_314`、`test_315`、`test_359`、`test_360`、`test_363`、`test_364` 与物理族）；**正面读数一格不许改**。唯一反证就是那条注入的，换成“把读数在内存里改坏”那一档，或删掉并写清它判不了什么。

## 验收

`mise run build` 绿；物理族全部判据绿（`test_01*`、`test_06*`、`test_07*`、`test_10*`、`test_11*`、`test_314*`、`test_315*`、`test_359*`、`test_360*`、`test_363*`、`test_364*`，以及探针与烘焙带物理的那几族）；`mise run lint` 绿。

## 判不了什么

写清哪些臂因为删掉注入而消失、它们原来拦的是什么、现在由谁拦（或没人拦）。
