# 02: 会话与求值层不再读注入

**Status:** ready-for-agent

这一片是最大的一片，涉及这些文件里的注入（详见 `grep -rl 'TEST INJECTION' src`）：

- `src/session/`：`app_session.cpp`（`$MMDM_FILE_DIALOG_ANSWERS`、`$MMDM_OPERATOR_NO_ACCOUNTING`、`$MMDM_SESSION_DIRTY`、`$MMDM_SESSION_MODEL_NAIL`、`$MMDM_STATE_VERSION_STUCK_ON_WRITES`、`$MMDM_WINDOW_NO_FRAME_CACHE`）、`app_session_load.cpp`（`$MMDM_EXPORT_HOLD`）、`app_session_rows.cpp`、`bone_overlay.cpp`、`edit_seam.cpp`、`gizmo*.cpp`、`model_usage_cells.cpp`、`row_model.cpp`、`selection.cpp`、`timeline*.cpp`、`viewport_scene.cpp`
- `src/eval/`：`gesture_override.cpp`、`ik_apply.cpp`、`internal_ik.cpp`、`skeleton_evaluator.cpp`

## 要做的

与 01 同形：删产品站点（读、分支、`[WARN]` 行），删判据里指着它们变红的臂，正面读数不改；唯一反证是注入的那几条按"改答案里的值"或"删掉并写清判不了什么"处理。

**两个必须当产品面处理、不许简单删掉的**（删之前先判断，判完写进 Report）：
- `$MMDM_FILE_DIALOG_ANSWERS` / `$MMDM_EXPORT_HOLD` / `$MMDM_EXPORT_PROGRESS` / `$MMDM_EXPORT_CANCEL_AFTER`：这几个是**驱动 GUI 走完一条路**的手段。要么它们变成真正的产品面（进 `--help`、有文档、与既有产品面同等对待），要么用别的门（控件算子、`run_script`）替掉，要么那条判据删掉。
- `$MMDM_MODEL_THREADS*` 那一族：它是**产品的配置旋钮**（并行开关），保留，但它们名字里那些"`_SKIN_ROUND`/`_SHIFT`/`_WARNINGS_BY_FINISH`"的注入臂要单独判——只留配置，不留翻转。

## 验收

`mise run build` 绿；读数面/求值面/装配面/窗口面的既有消费者绿（`test_02*`、`test_03*`、`test_04*`、`test_05*`、`test_12*`、`test_13*`、`test_14*`、`test_15*`、`test_16*`、`test_17*`、`test_18*`、`test_19*`、`test_20*`、`test_21*`、`test_302*`、`test_305*`、`test_307*`、`test_311*`、`test_324*`、`test_325*`、`test_326*`、`test_341*`、`test_342*`、`test_349*`、`test_357*`、`test_358*`、`test_361*`、`test_362*` 与 `test_3[0-9][0-9]*` 其余）；`mise run lint` 绿。整档留给主控。

## 判不了什么

写清哪些臂消失、原来拦什么、现在谁拦。
