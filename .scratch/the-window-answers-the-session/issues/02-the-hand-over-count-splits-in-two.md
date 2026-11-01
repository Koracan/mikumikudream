# 02: 交画面拆两格

**What to build:** 交画面的计数分成两格：被驱动的交画面（跟上一处调度交出去的那一次）与常驻拍自己画的那些。控制端口那块声明文字跟着改成事实。

**Blocked by:** None (can start immediately)

**Status:** claimed

- [x] 常驻拍关着的窗口上，一次算子调用让"被驱动"那一格恰好加一，"常驻拍"那一格不动
- [x] 实时预览窗口上两格各自都在涨，互不代偿
- [x] 声明文字不再说这一格数的是"点名外观的请求"，也不再让一格同时数两件事
- [x] 报告里给出两格在一扇实时预览窗口上的前后读数，并在一次纯会话侧调用上给出两格的前后读数

## Report

落地：分支 `t02-handover-cells`；`c4d12d0a` 领票，实现是第二个提交，带这份 Report 的是第三个提交（号不写进票——写进去就改了这份票自己）。

### 建了什么

- 交画面的计数从一格拆成两格，加上原来那格一共三格，一格一义：
  `driven_handovers`（被要来的那一次：点名外观、`screenshot`、`flush`、时间视图那段装配路径）、
  `beat_handovers`（常驻拍那条窄路 `hand_over_the_beat`：常驻拍自己、拖动的一个显示帧、属性面板取消）、
  `geometry_handovers`（控件那一对像素变了之后重交手里那一批；这格本来就有，没动）。
- 数仍然只在一处数（`MainWindow::hand_over_session_scene`）：它多收一个"这一次是谁要的"（`HandOverBy`），四个调用点各自点名。没有默认值、没有别名、没有第二个入口。
- 旧名 `handovers` 不再出现。它从前数两件事，把它的意思悄悄缩到其中一件就是让一个名字改义；这一票换名而不留旧名。
- 行为不动：判词之后那一处同步还是只让控件跟上；点名那道门还在；被驱动的交画面还没有搬到跟上那一处（那是 05）。这一票只让计数数得清。
- 声明文字：票面点的那句"requests that named the appearance"**在树上已经不存在**——它在 `024adc6b`（control: the old shape is deleted）随整个 widgets 字段声明块一起被删掉了，那一格从此没有任何声明文本（"文本与代码不符"这另一半在那一刻就已经收掉了）。今天这条读数唯一的声明是算子表里那句 summary（`src/gui/interface_reading_operators.cpp`），它跟着改成点名两格交画面各自数什么；随包的 PYTHON-API-INTERNAL.md 由出口渲染，不手改。
- 协议号没动：`mmdm.control/8` 的五格（status / result / stdout / stderr / message）一格没变；`widgets` 是 Internal 可见性，按内部那份文档自己的口径（"名字可以改、可以删，机读出口的号不跟着涨"）不 bump。

### 消费面（同一次提交里跟上）

- `tests/test_110`：一次按压那几格读 `driven_handovers`，常驻拍那一段读 `beat_handovers`，"没人点名那几格不动"两格都读。
- `tests/test_114`、`tests/test_117`、`tests/test_174`：`handovers_of` 改成 `beat_handovers_of`（那三段判的都是常驻拍自己交的那几笔）。
- `tests/test_175`：`handovers()` 改成 `driven_handovers()`（"一次点名恰好交一次"判的是被驱动那一格）。
- `tests/test_366`：两条 helper 分开；点名那条臂读被驱动那一格，并新增一条"常驻拍那一格不动"（那条臂是导出预览，没有常驻拍，所以那格结构上是 0）；实时预览那两条臂读常驻拍那一格；"没人点名那几格不动"两格都读。
- `tests/test_367`：跟着 import 两个常量，造坏的那份读数两格一起带。
- `tests/test_185`：删掉一个没人读的常量 `WIDGETS_PARTS`——它复写这几格的名字，而产品才是那份事实；副本没人读就该删，不该改一遍接着留着。
- `tests/window_ledger.py`：test_175 启动说明那句"the handover count"改成"the driven hand-over count"。

### 读数（产品自己的计数格；`build/t02-readings.py`，一扇真窗口，`--port 0`，真显示）

| 那一跑走到哪 | driven | beat | geometry | 窗口自己的拍数 | 窗口手里那一批的帧 |
| --- | --- | --- | --- | --- | --- |
| 实时预览，什么都没做 | 0 | 3 | 0 | 3 | 0 |
| 实时预览，夹具刚打开（帧 [0..40]） | 0 | 11 | 0 | 11 | 0 |
| 实时预览，之后没人碰它 | 0 | 15 | 0 | 15 | 0 |
| 实时预览，一次 appearance 请求之后 | 1 | 18 | 0 | 18 | 0 |
| 实时预览，一次 screenshot 请求之后 | 2 | 23 | 0 | 23 | 0 |
| 导出预览，一次纯会话侧调用之前 | 2 | 25 | 0 | 25 | 0 |
| 导出预览，那一次调用之后 | 2 | 25 | 0 | 25 | 0 |
| 导出预览，一次 appearance 请求之后 | 3 | 25 | 0 | 25 | 40 |

- 实时预览窗口上两格各自在涨、互不代偿：没人碰它那一段 beat +4、driven +0；点一次名 driven +1、再截一张 driven +1，同一段里 beat 从 15 涨到 23（那是世界在走，不是被驱动的交画面落进了那一格）。
- 一次纯会话侧调用（`set_frame`，不碰任何控件）：把同一扇窗口切到导出预览（那里没有常驻拍，只有这次调用能改动计数），driven 2 → 2、beat 25 → 25，而会话的帧从 0 走到 40、窗口手里那一批还停在帧 0。今天一次只对会话负责的调用一笔都不交——这一票保持原样（那是 05 的事）。
- 常驻拍关着的窗口上，一次算子调用（appearance）：driven 2 → 3（+1），beat 25 → 25（0）。
- 那张图：`build/t02-live-window.png`（134176 字节，sha256 `16b08dec34d68e857f2aa61a2e1cf668ebb65b0d115bc00076d89d583e78cbf9`），由窗口自己那条 `screenshot` 算子交出。

### 反证（红 → 从副本还原 → 转绿）

把两格在 `hand_over_session_scene` 里互换（`HandOverBy::Driven` 记进 beat 那一格），重编，跑 `--pattern 'test_366_*.py|test_175_*.py'`：

```
counts: cases=13 passed=11 failed=2 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_175_the_batch_shares_the_asset_geometry...test_one_named_request_hands_the_scene_over_exactly_once: AssertionError: 0 != 1 : one named request handed the scene over 0 time(s) (the counter went from 0 to 0)
[FAIL] test_366_the_window_paints_nothing_until_the_appearance_is_named...test_the_naming_hands_the_sessions_own_batch_over_once: AssertionError: 0 != 1 : the request that named the appearance moved the driven hand-over count by 0 (it was 0, it is 0)
```

读数文件 `build/test-results/20261101T043038Z-pattern-j7.txt`。红的两条正是"一次点名恰好交一次"那两条，点的都是被驱动那一格。然后从副本（`build/t02-shell.cpp.orig`，不是 `git checkout --`）还原、touch、重编。

### 验收

- `mise run build` → OK（`build/mmdm.exe`）。
- `mise run lint` → 绿。
- `mise run portable-build` → OK（`test_379` 那六条反证要读交付产物的字节，不跑它那六条就是 skip）。
- `mise run test --tier fast --no-build -j 7` → 读数文件 `build/test-results/20261101T044151Z-fast-j7.txt`：
  `[RUN] tier=fast jobs=7 elapsed=291.9s cases=2405 pass=2405 fail=0 error=0 skip=0 unknown=0`；
  终端那份 `counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green`；
  头部 `#20261101T044151Z-fast-j7 fast …@335c49ac …(dirty=no, branch=t02-handover-cells, cpus=14, stale=no)`。
- 没有新模块：这一票改的是既有消费者的读法；加的一条断言（点名那次请求不动常驻拍那一格）落在既有那条"一次点名恰好交一次"里面。

### 判不了什么 / 没做的

- 随包的那份控制端口文档没有可跟的地方：它由 `src/control/control_port_declaration.cpp` 的两块声明渲染，那两块里没有交画面这两格。要让它说这两格，先得把这两格搬回声明块——那是把一条 Internal 读数升成端口契约，这一票没做这个决定。
- `geometry_handovers` 这一跑没动过（我没有造一次真窗口的尺寸变化），所以它没有前后读数。
- "互不代偿"在结构上由"一处计数 + 调用点点名来源"保证；读数只证明这一次没有代偿。
- 这一跑用的 pendulum 夹具是 [0..40]，`set_frame(40)` 之后窗口手里那一批仍停在帧 0（今天的形状：只有人点名才交画面）；它该不该跟上不是这一票判的（05）。

### 机器状态

读数与三趟测试取在 14 逻辑核的机器上，同时另一棵 worktree 上有第二个 agent 在构建与测试（我这半边 7 核，测试一律 `-j 7`）。所有读数都是同一扇窗口里的前后差，不报速率；没有一条判据读钟、睡眠或时长上界。

### 写的注释（一处）

`tests/test_366_…` 那一句"这一条臂没有常驻拍（导出预览），所以那一次点名一格都不该落到常驻拍那一格上。"——必须写：不写的话读的人会以为这条断言与"被驱动那一格恰好 +1"重复。产品代码这一票没有加注释。
