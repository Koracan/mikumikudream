# 04: 剩下的会话侧注入与三个恒定的读数格

**Status:** claimed

合入 02 之后主检出是**红的**：`test_337_the_overlay_is_a_template_and_an_instance::test_a_camera_move_expands_at_most_three_records_per_bone` 读到 `expanded 0 vertices for 4 bone(s)` —— 因为 `bone_overlay_expanded_vertices` 这一格在删掉 `$MMDM_OVERLAY_EXPAND_EVERY_DRAW` 之后**恒为 0**，而那条判据还在读它。这一票先把主检出修绿，再把会话侧剩下的注入删干净。

## 一、先修红（最高优先）

三个"删掉注入之后恒定的读数格"必须连生产者与消费者一起消失，不许留一个永远报同一个值的格子：

1. `bone_overlay_expanded_vertices`（`BoneOverlayReading::expanded_vertices` 一路：`src/gpu_render/bone_overlay_layer.*` → `src/gpu_render/offscreen_frame.cpp` → 账本/答案行 → 判据）。`test_337` 读它的那条臂（"a camera move expands at most three records per bone"）整条删掉，并写清它原来拦什么、为什么现在没有可读的东西拦它。
2. `edit_bypassed` / 答案里的 `bypassed` 键（`src/session/edit_seam.*` → `src/gui/session_executor.cpp` → `src/session/app_session_edit.cpp`）：现在恒 `false`。把这一格连声明、连消费者一起删；判据里读它的臂一并删或改判"绕过的写仍被点名"这一件还在的事（若那件事已无产品面，就整条删）。
3. `let_this_call_lose_its_line` 现在是空方法，只剩 `src/gui/session_executor.cpp:675` 一个调用者：把方法与调用一起删。
4. `test_337` 里 `the_run(injected=...)` 那第二跑已经与第一跑逐字相同（白跑）：拆掉那个参数与它的调用。

## 二、再把会话侧剩下的注入删掉

这些是 02 没做完的（`grep -rn 'TEST INJECTION' src/session` 还剩 20 处）：

- `gizmo.cpp`、`gizmo_session_controllers.cpp`、`gizmo_session_ops.cpp`：`$MMDM_GIZMO_DRAW_ALL_HANDLES`、`$MMDM_GIZMO_HIT_NEAREST`、`$MMDM_GIZMO_FLIP_AXIS`、`$MMDM_GIZMO_IGNORE_CONSTRAINT`——连着 `GizmoHandleHit.injected/violation` 与 `injected_seams` 那一路一起走。
- `timeline.cpp/.h`、`timeline_edit.cpp`、`timeline_frame_cache.cpp`、`timeline_world.cpp`：`$MMDM_TIMELINE_CACHE_CORRUPT`、`$MMDM_TIMELINE_WRITE_EDIT`、`$MMDM_TIMELINE_SHRINK_LAST_FRAME`、`$MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD`、`$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE`、`$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT`、`$MMDM_MODEL_IDENTITY_FROM_POSITION`、`$MMDM_PROJECT_PAD_AN_EMPTY_SCENE`、`$MMDM_CACHE_COUNTS_FROM_THE_BATCH`、`$MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY`；`$MMDM_TIMELINE_INJECT_WORLD_INPUT` / `_FRAME` 与 `$MMDM_TIMELINE_TIME_BASE` 要先判（大概率分别是"造一个世界输入"与"配置时间基准"，留下并写理由）。
- `viewport_scene.cpp`：`$MMDM_VIEWPORT_CORRUPT_VERTEX`、`$MMDM_VIEWPORT_POSE_IDENTITY`、`$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH`、`$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH`。
- `app_session_load.cpp` 的 `$MMDM_EXPORT_HOLD`：判它是不是"让导出慢下来以便走到取消/进度那一步"的外部模拟；若是，留下并写理由；票面要求它变成产品面的，写清没做与为什么。

规矩同前：反证只能从外面伪造；伪造不出来的，**整条判据连正控一起删**并写清原来拦什么、现在由结构保证什么。

## 三、验收

`mise run build` 绿；`test_337*`、`test_16*`、`test_33*`、`test_256*`、`test_257*`、`test_264*`、`test_295*`、`test_311*`、`test_62_*`、`test_090*`、`test_319*`、`test_361*`、`test_363*`、`test_364*` 全绿；`grep -rn 'TEST INJECTION' src/session` **零命中**（你判"留"的那几条若仍打印它，Report 点名并说明为什么不删）；`mise run lint` 绿。

判据号若确实要新增，用 **374、375、376**。

## 边界

- 你可以动 `src/session/**`、以及上面那三个恒定格在 `src/gui/session_executor.cpp`、`src/gpu_render/*` 里的消费者行；**不要动 `src/physics/**`（另一条道在跑）、不要动 `src/gui` 里那几条注入（下一张票管）。**
- 不要动 `tests/test_110*`。
- 分多次提交：先"修红 + 删三个恒定格"，再"删注入"，再"判据"，最后 Report。
