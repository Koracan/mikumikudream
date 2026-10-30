# 03: 界面层与注册表不再读注入

**Status:** claimed

这一片是 `src/gui/**`、`src/registration/**`、`src/control/**` 里的名字。规矩与 01、02 同：只删**错误逻辑分支**；配置旋钮、外部模拟、取读数门留下并写理由。

## 清单（我数的，你可能还会发现别的）

- `src/gui/properties_panel.cpp`：`$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME`
- `src/gui/session_executor.cpp`：`$MMDM_QUIT_PROMPT`、`$MMDM_WINDOW_SYNC_HALF`
- `src/gui/the_catch_up_seam.cpp`：`$MMDM_WINDOW_SYNC_HALF`（同一件事的第二处）
- `src/gui/shell.cpp`：`$MMDM_EXPORT_CANCEL_AFTER`、`$MMDM_EXPORT_PROGRESS`、`$MMDM_VIEWPORT_IGNORE_GEOMETRY`、`$MMDM_WINDOW_HIDDEN_MS`、`$MMDM_WINDOW_ZERO_VIEWPORT`
- `src/registration/registration.cpp`：`$MMDM_OPERATOR_READING_ARM`
- `src/control/**`（若在）：`$MMDM_CONTROL_PORT_MODAL`、`$MMDM_CONTROL_PORT_SEND_FAULT`、`$MMDM_CONTROL_PORT_QUIT_FAULT`、`$MMDM_DATA_DIR_ANSWER_FAULT`、`$MMDM_OPERATOR_ANSWER_FAULT`、`$MMDM_OPERATOR_ANSWER_REFUSAL`、`$MMDM_OPERATOR_SILENT_ANSWER`

## 我的初判（你要自己核，核完列"删/留"表）

- 删：`PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME`、`WINDOW_SYNC_HALF`、`VIEWPORT_IGNORE_GEOMETRY`、`WINDOW_ZERO_VIEWPORT`、`OPERATOR_READING_ARM`——它们都是"把真答案写成假的"。
- 判：`QUIT_PROMPT`、`EXPORT_PROGRESS`、`EXPORT_CANCEL_AFTER`、`WINDOW_HIDDEN_MS`——若它们只是让一条流程走到某一步（造一条慢的导出、一个关闭确认框），那是外部模拟，留。
- 留（大概率）：`src/control` 那几条故障注入——它们让**线路**不可靠（模拟外部），不是让产品逻辑写错。留着并在表里写理由；若某一条其实是把答案写错，就删。

## 判据

每条被删的注入，指着它变红的臂按新规矩处置：能外部伪造读数就换那一档；伪造不出来就**整条连正控一起删**，并在 Report 写清原来拦什么、现在由结构保证什么；只是顺手的注入臂则留正面。

判据号用 **377、378**。

## 验收

`mise run build` 绿；窗口族与界面族既有判据绿（`test_1[0-9]_*`、`test_2[0-9][0-9]_*`、`test_3[0-9][0-9]_*` 你用手上那份能跑的范围）；`mise run lint` 绿；收尾 grep 你这一片 `TEST INJECTION` 零命中（判"留"的若仍打印它，Report 点名）。
