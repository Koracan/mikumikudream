# 11: 那些没打自称、也没人审过的开关

**Status:** claimed

票 06 收尾时量到一件事：产品里还有 **12 个开关**，它们不打 `TEST INJECTION` 字样（所以按字面量扫的那几轮都没碰到），但名字就在交付产物的字节里：
两份产物各 11 处 / 14 处。票 06 的 Report 第五节逐名列了它们。

## 名单

物理（8）：`$MMDM_PHYSICS_NO_WRITEBACK_GATE`、`$MMDM_PHYSICS_CONTINUE_RESETS`、`$MMDM_PHYSICS_SNAPSHOT_NUDGE`、`$MMDM_PHYSICS_NO_INERTIA_UPDATE`、
`$MMDM_PHYSICS_SNAPSHOT_INTERVAL`、`$MMDM_PHYSICS_SNAPSHOT_CAPACITY`、`$MMDM_PHYSICS_SNAPSHOT_SKIP`、`$MMDM_PHYSICS_SNAPSHOT_LIFECYCLE`（`src/physics/bullet_physics_stepper_{snapshot,contacts,internal}.cpp`）
焙焙（1）：`$MMDM_BAKE_NO_NONFINITE_GATE`（`src/bake/bake_operator.cpp`，函数就叫 `no_nonfinite_gate_red_arm()`）
另三（一张票都没点过）：`$MMDM_SESSION_HOST_CLAIM_HOLD`、`$MMDM_SESSION_HOST_PUBLISH`（`src/cli/session_host.cpp`）、`$MMDM_UI_LANG_CLICKS`（`src/gui/entry_commands.cpp`）

## 要做的

1. 逐条判：它是“为了让判据变红而留的错误逻辑分支”，还是“配置旋钮 / 外部模拟 / 器械自检”（后三类留）。
   判完列表写进 Report：名字 / 在哪个文件 / 删还是留 / 一句理由。
2. 删的那些：连它读的变量、分出去的路、以及**指着它变红的那几条臂**一起删；从外面伪造不出来的，整条连正控一起删并写清原来拦什么。
3. 把 `tests/test_379_the_artifact_claims_no_test_injection.py` 扩成**两份产物都不允许出现任何活着的开关名**（以你判完之后的那个名单为准），红里点名文件、名字与偏移；B、C 两臂对两份各判一次。
   这一步是 spec 里“交付产物里不许出现任何一个注入名”那半句的守门人。
4. 票 01 的 Report 有一处事实错误（“快照那一族从来没打过 `TEST INJECTION`”——这正是它们躲过字面量扫的机制）：在 01 票面末尾追一句更正，写清是主控要求补的。

## 验收

`mise run build` 绿（两份产物）；`test_379*` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。

## 判不了什么

写清哪些开关的臂消失了、原来拦什么、现在谁保证；以及“产物里没有那个名字”与“产品里没有那条分支”之间的距离。
