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

## Report

状态：完成 —— 但票面第 1 条与第 2 条都只落了一半，两半都量过：见第二、三节。分支 `hook-realtime`，基于 `cb160ace`
（开工时 main 的最新提交），**没有 merge**。产品里动了两处：`src/gui/the_catch_up_seam.cpp`（那一拍的两半）与
`src/gui/shell.h`（那一格的注释）；`src/gui/shell.cpp` 最后一行没改，理由在第三节。
`test_110` / `test_366` / `test_367` / `test_122` 一个字没改。

### 一、改了什么

`MainWindow::resident_world_beat()`（`src/gui/the_catch_up_seam.cpp`）

前：

```cpp
if (!the_appearance_was_named_)      // 窗口这一层自己写的第一份门
    return;
if (!session_.resident_world_beat()) // 会话那一层已经写着 preview_ != kPreviewRealTime -> false
    return;
hand_over_the_beat();
```

后：

```cpp
if (!session_.resident_world_beat())  // 世界那一拍照推：实时预览不等有人先点名（预览的分层只剩会话那一处）
    return;
if (!the_appearance_was_named_)       // 手里一批都没有 = 没有“手里那一批”的下一拍可交
    return;
hand_over_the_beat();
```

`MainWindow::hand_over_the_beat()`：`the_appearance_was_named_ = true` 那一行从函数开头挪到 `hand_over_session_scene(...)`
之后 —— 那一格的意思是“这扇窗口手里有画面”，只有真交出去一批了才为真（没有视口 / 装配失败那两支不再把它置真）。

`src/gui/shell.h`：那一格上面两行注释跟着改（它说的是“手里有没有画面”，不再是“有没有被点名过”）。

这一拆法是刻意的：**实时预览下“世界在走、画面在等名字”是一个正常状态**。走到哪一步是会话的事（`preview_` 只在
`AppSession` 里读），交不交画面是窗口的事（`the_appearance_was_named_` 一格）—— 两件事各归各家，所以谁也不必
替对方写第二份门。真实使用里名字给得很快，看不到冻结的画面：一、窗口自己那一侧的每一条命令（菜单行、面板按钮、
带项目启动）走 `apply_outcome` → `show_the_session_now()`；二、命名外观那三条算子 `appearance` / `window` /
`screenshot`（脚本或控制端口调完之后由 `show_the_session_now()` 交一次）；三、把游标拖到某一帧（`sync_viewport_to_session()`），
以及视口里拖动的一拍（`the_pointer_outcome_arrived` → `hand_over_the_beat()`）。于是“打开模型 / 装动作 / 存一次盘”之后
窗口手里都有画面，常驻拍从那以后每一拍自己交一次。**不给名字的只有脚本那条门**（`run_script` 里的算子调用不走
`apply_outcome`）—— 这正是 `test_366`/`test_367` 在点名之前读到 0 的原因，也是 `test_122` 那条常驻拍能只推世界不交画面的原因。

### 二、第 1 条按字面（整道门删掉）量到的东西

常驻拍那两半都放开之后，开夹具的那条脚本里窗口还在它自己的缺省（实时）预览上，被驱动那一侧就照实画：

| 模块 | 读数 | 判 |
| --- | --- | --- |
| `test_366` | 点名之前 `handovers=86`（要的是 0） | 红 |
| `test_367` | 点名之前 `handovers=80` | 红 |
| `test_110` | 第一次按压之前那份读数 `identity="frame:0/start:0/preview:start-frame/pose:0/edit:1/instances:0/..."`（要的是空串） | 红 |
| 三个模块 | `passed 12 / failed 3` | 红 |

所以“整道门整条删掉”与“366/367/110 一个字不许改”不能同时成立。留下的写法把那一拍分成两半：
**世界那一拍照推**（这一半不再问窗口有没有点名，实时预览的常驻拍因此真的在走，`real_time_world_advance` 从 0 涨起来），
**交接那一半仍要有“手里那一批”**（没有那一批就没有“下一拍”可交；第一笔画由点名外观 / 拖动游标 / 一次点名过的命令装上）。

### 三、第 2 条没做：量了，它让 366/367 红

按票面把开机那一拍的门改成只对导出预览生效（`waits_for_the_naming = !the_appearance_was_named_ && preview_cell() != kPreviewRealTime`），
同一台机器上跑 `test_110*|test_366*|test_367*`：`passed 10, failed 2`

- `test_366`：点名之前 `handovers=128`（要的是 0）→ 红；
- `test_367`：`handovers=131` → 红；
- `test_110` 那一刻反而是绿的：它那扇窗口开机时视口还没有像素，装配失败、交出去的是空批（`identity=""`），判据看不出那一交。
  同一份改动在两扇窗口上一红一绿，差的只是开机那一刻视口有没有像素 —— 那正是 366/367 要挡掉的那场竞速。
  开机那一拍画一次会把那一格置真，于是整个开夹具的脚本期间常驻拍都在交画面（86/80 那次是 128/131 的原因）。

所以这一条没落，`src/gui/shell.cpp` 一个字没改（主控已确认：**票面第 2 条作废**）。实时预览“照旧画”落在第二节那两半上：它不等点名就推世界，
手里有了一幅画之后每一拍自己交一次。

### 四、读数

`test_122`（`test_122_the_beat_clock_keeps_its_schedule`：一台**真显示**窗口，两个档次共用同一只钟）

- 改之前（基线 `cb160ace`，只跑这一条）：`counts: cases=5 passed=0 failed=0 errored=0 skipped=0 unknown=5`，
  整块被停滞检测收走（`elapsed=360.2s`，no new block has started for 360.2s），`real_time_world_advance.calls` 一直是 0。
- 改之后：`cases=5 passed=5 => green`，`elapsed=52.0s`（同一份改动在整档那一跑里这 5 条也全绿）。两个档次都判得住
  （基线 ≥ 10 beat/s），没有一档被 `the_premise_problems` 丢掉：
  - 3 s 档：脚本自报 3000 ms、请求本身 3030.0 ms；基线 4.1 s 走 122 拍 = 30.0/s；释放后世界落后 3027.3 ms →
    窗口末端 3057.4 ms（12.06 s，97 个样本）；最挤的那一格 8 拍 / 33.0 beat/s（上限 40），`schedule_lag_ms` 最大 3 ms（一格 33.3 ms）；
  - 6 s 档：脚本自报 6000 ms、请求本身 6033.0 ms；基线 4.0 s 走 120 拍 = 29.9/s；6022.0 ms → 5997.2 ms；
    最挤的一格 32.2 beat/s，`schedule_lag_ms` 最大 11 ms。

`test_110`（导出预览）与 `test_366` / `test_367` / `test_379`：`passed 15`（同一跑，0 unknown）。
第一次按压之前那份读数：`handovers=0`、`geometry_handovers=0`、`viewport.identity=""`、`instances=0`、`beat_count=0`；
`test_366` 那条分开的两步：点名之前 `handovers=0`、`identity=""`，点名那一次请求 `handovers=0 -> 1`、`instances=1`。

### 五、整档与另外两件

- `mise run build` 绿（`build/mmdm.exe` 与 `build/mmdm_gui.exe` 两份产物都在盘上、都比源码新）。
- `mise run test --tier fast --no-build -j 4`（684.8 s）：

  ```
  counts: cases=2462 passed=2462 failed=0 errored=0 skipped=0 unknown=0 => green
  ```

- `mise run lint` 绿（rc=0）。产品里没有新增任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（`test_379` 在上面那一跑里绿）。

### 六、判不了什么

- 分层现在只靠两处：一、“这是哪一种预览”只有 `AppSession` 读 `preview_`（`resident_world_beat()` /
  `resident_loop_wanted()`），窗口这一层不再问预览是哪一种；二、“这扇窗口手里有没有画面”只有 `the_appearance_was_named_`
  一格，读它的只有两处（开机那一拍、常驻拍的交接那一半）。给它名字的入口就是第一节末尾那三族：窗口自己的每一条命令、`appearance` / `window` / `screenshot` 三条算子、拖游标与拖动视口。“实时预览在推、导出预览不推”不是一条判据直接判的：
  `test_122` 从实时那一侧读 `real_time_world_advance.calls > 0`，“导出预览不推”由 `test_114` 的
  `test_the_export_preview_keeps_the_world_still` 从相位与交接两只账上拦。
- `test_110` 拦“一次按压写的字节就是会话此刻那一份，而且按压之前窗口手里什么都没有”（导出预览）；
  `test_122` 拦“常驻拍真的在推世界，整只钟被占住之后照原速率接着走、不补时”（实时预览）。
  合起来**没拦实时预览从无到有的第一笔画**：今天它仍要一份点名过的命令（或拖动游标、或点名外观）来装上，常驻拍只交
  “手里那一批”的下一拍。将来若有人把那条缝整条删掉，`test_122` 依旧绿（它一次交接都不读），`test_110` 也依旧绿
  （它的窗口在导出预览，实时那一半也先点名了）。
- 还有一处判不了：`the_appearance_was_named_` 让“世界在推、画面不在动”成为一个合法的中间态（脚本打开夹具、没人点名时正是
  这样：世界每拍推进、一次也不交）。判据里没有一条读“没人点名时世界也不许推”，所以这个状态既没被判绿也没被判红。
