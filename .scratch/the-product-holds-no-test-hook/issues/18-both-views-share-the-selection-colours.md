# 18: 两扇视图共用一份选中的颜色

**Status:** claimed

结构视图现在按用户拍板的画法画完了：成员 `#4772B3`、主选中 `#5A90D6` + 加粗，一个地方画完，竖线没了（票 17）。
但**时间视图还是自己那套**：`src/gui/time_view.cpp:303` 对标记过的行一律 `fillRect(..., palette().color(QPalette::Highlight))`，只有主选中那行 `setBold`（`:305`）。
于是同一份选中在两扇视图里是两种样子：结构视图两种蓝，时间视图一种蓝 + 粗体。

## 要做

1. 把"这一行是主选中 / 是成员 / 都不是"与那两个颜色抽成**一份**（一个头文件，例如 `src/gui/selection_paint.h`：三个取值的枚举 + 两个颜色 + 一个 `paint_of(mark)`），结构视图与时间视图都从它取，**不许各写一份颜色值**。
2. 时间视图改成同一个画法：成员 = `#4772B3`，主选中 = `#5A90D6` + 加粗，蓝底白字；其余不画。它自己那份 `RowMark` 语义不变（谁是主选中、谁是成员仍由会话那一格决定）。
3. 若时间视图有可判的读数能说"这一行被画成什么"，加上（与结构视图 `row_paints` 同口径，且与画家用同一个判定函数）；没有就不要为它新造一个只为判据存在的格子——那正是这一批在删的东西。
4. 判据：现有 `test_254*`/`test_356*` 里读 `RowMark` 的照旧；**只有当你新加了读数**才补一条判据，且反证只能从外面把读数改坏。

## 边界

- 工作目录 `.dsh/wt/view-colors`（分支 `view-colors`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/gui/time_view.{h,cpp}`、`src/gui/structure_view.{h,cpp}`（只许把颜色搬到新头文件）、新头文件、`tests/window_ledger.py`（若窗口趟数变）、以及你新加的判据。
- 产品里不许出现任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量；判据不读 `src/` 文本、不取钟、不 sleep、不判像素颜色；`mise run lint` 绿；`-j 4`。
- 一次提交（实现 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。**再出两张图**（结构视图一张、时间视图一张，都带一个三成员选中）存 `.dsh/logs/`，把路径与你在图上量到的行颜色报上来。

## 判不了什么

写清："两扇视图共用一份颜色"靠什么保证（一个字面量只有一个定义处，还是靠报告）；颜色本身像不像 Blender 没有判据。
