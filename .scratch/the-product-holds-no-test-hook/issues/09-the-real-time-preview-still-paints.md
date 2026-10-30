# 09: 实时预览仍然要自己画：那道门只对导出预览生效

**Status:** claimed

票 05（刚合入的那一道接缝修复）把“没人点名外观就不画”这道门开到了**两个预览**上。导出预览那一半是对的（票 110 要的就是它），实时预览那一半是错的：
**实时预览本来就是“看着它动”的那一种，它不需要有人先点名外观才开始推世界。**

## 现场（我读的代码与读数）

- \`MainWindow::resident_world_beat()\`（\`src/gui/the_catch_up_seam.cpp\`）开头就是 \`if (!the_appearance_was_named_) return;\`。而\`AppSession::resident_world_beat()\` 本身已经\`preview_ != kPreviewRealTime → false\`——两道门叠在一起，实时预览也被挡了。
- 后果：\`test_122_the_beat_clock_keeps_its_schedule\` 的前提是 \`phases.real_time_world_advance.calls > 0\`，它在这台机器上一直是 0（\`beat_count\` 从 7 涨到 26 也不动），于是那个重试循环永不退出、整块被停滞检测收走，整档快档因此\`unknown=5\`。
- 它不是环境问题：\`test_110\`与\`test_366\` 判的都是**导出预览**，而\`test_122\` 判的是**实时预览**的常驻拍。这一票把两个预览分开。

## 要做的

1. \`resident_world_beat()\` 那道\`the_appearance_was_named_\`门去掉（实时/导出的区分已经在 \`AppSession\` 那一层，不要在窗口这一层再写一份）。它自己画了一批之后，把\`the_appearance_was_named_\`置为真（那一格的意思就是“这个窗口手里有画面了”）。
2. 开机那一拍的门（\`src/gui/shell.cpp\` 里\`the_window_just_came_up && !the_appearance_was_named_\`）只对**导出预览**生效，实时预览照旧画。
3. \`test_110\`、\`test_366\`、\`test_367\` 一个字都不许改；\`test_122\` 一个字也不许改（它是对的，错的是产品）。
4. 若\`test_122\`的前提在实时预览下恢复后仍然不成立，**不许改它的重试循环或门槛**：停下来在 Report 里写清你量到的一切并回报我。
5. 产品里不许出现任何 \`$MMDM_*\` 开关或 \`TEST INJECTION\` 字面量；\`test_379\`的两份产物必须仍然 0 处。

## 验收

\`mise run build\` 绿（两份产物）；**整档** \`mise run test --tier fast --no-build -j 4\` 必须绿（\`unknown\` 也不许有）；\`test_379*\`、\`test_110*\`、\`test_366*\`、\`test_367*\`、\`test_122*\` 全绿；\`mise run lint\` 绿。

## 判不了什么

写清实时预览与导出预览在“画不画”上的分层现在靠什么保证；\`test_110\`与\`test_122\` 各自拦什么、合起来又没拦什么。
