# 17 报告：器械回到上限以内，一族一份文件

分支 `stageii/17-the-instrument-fits-the-cap`，基线 `bae4c3cc`。三个提交：

- `04d6e211` 拆开：十六族各一份，外加共用件；主文件 2063 → 134 行。
- `abf21a3d` 合并 main（07c2 在这期间落地）：第十七族 gesture-writes 一并搬进同一套命名；主文件 139 行。
- `1f914ce3` 一处注释跟着它描述的函数走（见第七节）。
- 本报告与 `docs/agents/test-disciplines.md` 的第 6 节。

拆分是搬运：没有一条断言、一个步号、一行文案被改写。唯一动过的非测试文件是 `src/host_next/CMakeLists.txt`（把三份手写源文件换成 `tests/probes/*.cpp` 的 GLOB）。

## 一、新布局

```
tests/the_shadow_tree_runs.cpp        139   器械自己的两条写者 + main（注册 → 探针表 → 总账）
tests/probes/probe.h                  217   Probe、shape_name、yes_no、两个以上族共用的两处读数、整支器械的依赖集
tests/probes/probe_the_state.cpp       34   state 一族：格子与 state-cells-shape 三条形状断言
tests/probes/probe_the_rows.cpp        39   row_model 两次命中与一次伪造键后的重拼
tests/probes/probe_the_rig.cpp         65   properties/handles/ik_graph/dump_bones/model_usage
tests/probes/probe_the_digest.cpp      49   digest、content_digest、timeline
tests/probes/probe_the_ledger.cpp      38   derived_store 的账与 derived_store_budget
tests/probes/probe_the_history.cpp    121   史的三个写者、作用域收尾的检查点、撤销与重做
tests/probes/probe_the_loaders.cpp    175   open_session、新开/存/开两次往返、pin、反证
tests/probes/probe_the_writes.cpp      85   器械自己的视图写者落地、appearance 前后对照、店的结算
tests/probes/probe_the_scene.cpp      202   add/delete/move_model 与三条按名拒绝
tests/probes/probe_the_view_writes.cpp 162  十三个视图写者与三条按名拒绝
tests/probes/probe_the_world.cpp      255   world_diagnostics 的建、回放、命中与上限
tests/probes/probe_the_edit_writes.cpp 304  十三个编辑写者各一次与它们的排面
tests/probes/probe_the_picture.cpp    222   pick/render_frame/render_display 与同一帧两份字节
tests/probes/probe_the_motion_loaders.cpp 197 open_motion/open_camera、工程往返与按名拒绝
tests/probes/probe_the_gizmo.cpp      323   拖拽的起、动、重放、放手与候选的丢弃
tests/probes/probe_the_graphs.cpp     339   约束图的推导与那一个镜头键
tests/probes/probe_the_gesture_writes.cpp 496 五个姿态写者与两个旧动词
```

每族两个文件：`.h` 只有 `#pragma once`、`class Probe;` 前向声明与入口（`probe_the_<族>`，需要时加 `register_the_<族>_doors`）；`.cpp` 是这一族的读数。旧的 `tests/the_probe.h`、`tests/the_gizmo_probe.*`、`tests/the_graphs_probe.*`，以及 07c2 建在 `tests/` 根上的 `the_edit_writes_probe.*`、`the_gesture_writes_probe.*`，全部并进这一套命名，没有第二套形状留在 `tests/` 根上。

## 二、主文件只剩什么

三件事，139 行：

1. `the_cursor_moves` 与 `the_edit_data_moves`——器械自己的两条写者；
2. `main` 的注册（十七族的注册函数与器械自己的各扇门），紧接着打印注册表名字；
3. 探针表（`std::array<Probe, 17>`，十七行调用）与最后的总账 `instrument done steps=N failures=M`。

其余器械门跟着用它的族走：`instrument_stand_on_the_first_model` 在 `probe_the_edit_writes.cpp`，`instrument_set_the_viewport_pixels` 在 `probe_the_picture.cpp`，gizmo 的三扇在 `probe_the_gizmo.cpp`。`main` 只留 `register_the_<族>_doors()` 这一行调用，顺序与原 `add_operator` 的顺序逐条相同。

## 三、为什么这样分

- 一个族一份：`Probe` 已经是"一族一份计数"，文件边界跟读数边界重合，某族红只在它那份文件里。
- 共用件只有两处落在 `probe.h`：`check_the_state_cells`（state 与 loaders 读同一个 state 答案）与 `the_count_cell`（scene、world、motion-loaders 三族都从答案文本里读计数）。只被一族用的读数（`the_order_cell`、`the_dropped_cell`、`the_first_name_listed`、`the_rows_holding_a_key`）留在那一族的 `.cpp` 的匿名命名空间里。
- 两份旧文件的依赖集并进 `probe.h`，于是十五个族文件的开头都只有三行：自己的 `.h`、`probe.h`；gizmo、graphs、gesture-writes 三份保留它们自己带的额外 include（它们比别的族多用了 `operators_next/gizmo_machine.h`、`eval/*` 这些）。
- `src/host_next/CMakeLists.txt` 改成 `file(GLOB ... CONFIGURE_DEPENDS tests/probes/*.cpp)`：下一票加一族是加一个文件，CMake 不用再动，`main` 只加一行。
- 规模：主文件 139 行（目标 ≤300），最大的一份 496 行（上限 1500），`tests/probes/` 三十五份共 3560 行。

## 四、步数逐字不变的证据

拆前那一跑用的是主检出里 07c2 之后的 exe（`main@b3bbc8e5`；本分支的 `git diff b3bbc8e5..main -- src` 为空），拷进本 worktree 的 `build/` 里跑——路径要一致，理由见本节末。两跑之间删掉那份 exe，它不该留在构建图里。

```
$ ./build/shadow_tree_runs.exe > /tmp/before.txt     # 拆前，17 族
$ ./build/shadow_tree_runs.exe > /tmp/after.txt      # 拆后，同一个 cwd、同一份前置
$ tail -1 /tmp/before.txt /tmp/after.txt
/tmp/before.txt: instrument done steps=388 failures=0
/tmp/after.txt:  instrument done steps=388 failures=0
$ wc -l /tmp/before.txt /tmp/after.txt
  1190 /tmp/before.txt
  1190 /tmp/after.txt
```

十七族的步数（两跑同一份）：

```
state 2 · rows 6 · rig 13 · digest 6 · ledger 3 · history 16 · loaders 24 · writes 10
scene 28 · view-writes 31 · world 40 · edit-writes 51 · gizmo 20 · graphs 48 · picture 23
motion-loaders 24 · gesture-writes 43          合计 388
```

原始的 `diff /tmp/before.txt /tmp/after.txt` 只有五处，十行，全部是 world 探针自己印的那一格 `elapsed_ms`：

```
501c501 ... "steps":242,"elapsed_ms":5.1758   ->   "steps":242,"elapsed_ms":4.8131
513c513 ... "steps":232,"elapsed_ms":0.219     ->   "steps":232,"elapsed_ms":0.2153
551c551 ... "steps":2,"elapsed_ms":1.4059      ->   "steps":2,"elapsed_ms":1.3
559c559 ... "steps":2,"elapsed_ms":0.0076      ->   "steps":2,"elapsed_ms":0.0077
567c567 ... "steps":4,"elapsed_ms":0.0501      ->   "steps":4,"elapsed_ms":0.0504
```

这一格是产品自报的一次耗时读数，同一支 exe 连跑两次也差这十行（对照：`diff before.txt before_again.txt | grep -c elapsed_ms` = 10，与上表同五处）。把这一格掩掉之后，两边的 diff 是空的：

```
$ sed -E 's/"elapsed_ms":[0-9.]+/"elapsed_ms":MASK/g' /tmp/before.txt > /tmp/before_masked.txt
$ sed -E 's/"elapsed_ms":[0-9.]+/"elapsed_ms":MASK/g' /tmp/after.txt  > /tmp/after_masked.txt
$ diff /tmp/before_masked.txt /tmp/after_masked.txt && echo 'masked diff = empty (exit 0)'
masked diff = empty (exit 0)
```

另有一格不在 diff 里但值得记一笔：同一支拆前的 exe 从主检出的 `build/` 里跑时，ledger 那一族的账报 `"profile":107`，从本 worktree 的 `build/` 里跑报 `118`。差的是十一个字符，正好是 `.dsh/wt/17/`：那一格是 exe 相对的 physics profile 文件路径的长度，与器械无关。把拆前的 exe 拷进本目录跑，读数就是 118，与拆后逐字相同。

## 五、红证

把 `tests/probes/probe_the_history.cpp` 里那条深度断言改成假（`depth_at_start + 1` → `depth_at_start + 2`），重编之后的读数：

```
step=3 history when=after-one-call edit=d527d3e2b1fc7ba6 depth=1 cursor=1
[FAIL] a call that is its own outermost scope pushed one cell
[ ok ] the cell the cursor now names is the value that call landed
...
instrument done steps=388 failures=1
[FAIL] instrument: 1 step(s) reported failure
$ echo $?
2
```

`git checkout -- tests/probes/probe_the_history.cpp`、重编之后：

```
instrument done steps=388 failures=0
```

恢复后的整份输出与拆后那份掩掉 `elapsed_ms` 之后逐字相同（`diff` 空）。

## 六、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，`[OK] build/mmdm.exe` |
| 1 | `mise run lint` | exit 0 |
| 2 | 拆前/拆后同一份输出 | 两边 `instrument done steps=388 failures=0`，1190 行；掩掉耗时那一格后 `diff` 空（见第四节） |
| 3 | `wc -l` | 主文件 139；最大一份 496；`tests/probes/` 三十五份 3560（见第一节） |
| 4 | 红证 | exit 2，`[FAIL] a call that is its own outermost scope pushed one cell`、`instrument done steps=388 failures=1`；恢复后 388/0 |
| 5 | `git diff --stat main HEAD -- src/` | 只有 `src/host_next/CMakeLists.txt`（3 insertions, 4 deletions） |
| 5 | `git diff --stat bae4c3cc HEAD -- src/` | `src/host_next/CMakeLists.txt` 与 07c2 带进来的三份 `src/operators_next/` 文件——后三份来自 main，不是本票写的 |
| 6 | `mise run test --tier fast --no-build -j 4` | `counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green`（`@1f914ce3`，dirty=no） |
| 7 | 本文件与 `docs/agents/test-disciplines.md` 第 6 节 | — |

## 七、卫生

- 每份都 ≤1500 行（最大 496），主文件 139 ≤ 300。
- 字符串字面量全英文，没有 CJK；没有 TODO、FIXME 或欠账注释；没有一条注释点名票号或文档。
- 没有新增、删除或合并任何探针：十七族与拆前一一对应，步数逐条相同。
- 注释只有一处动过：`the_count_cell` 上面那段原本同时描述紧挨着它的 `the_order_cell`，拆开之后那半句跟 `the_order_cell` 一起搬进 scene 那一份。文案与读数都没动。
- 没进任何档，没登记进测试机器的清单；它不是判据。
