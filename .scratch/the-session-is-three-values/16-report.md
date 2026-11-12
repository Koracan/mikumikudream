# 16 报告：器械按族拆开，史步骤装回

分支 `stageii/16-the-probes-are-per-family`，基线 `3c3de4f9`。三个提交：

- `dea5a431` 拆开：八个探针，每族一台自己的宿主；器械从 56 步变成 64 步。
- `7cbdb777` 装回史：`probe_the_history` 接上 08 的三个写者，深度与游标用相对值；64 步变成 80 步。
- 本报告。

`src/` 一个字节未动：`git diff --stat 3c3de4f9 -- src` 零行。

## 一、八个探针

每个探针的第一件事都是自己造一台宿主：

```cpp
mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
probe.say_a_new_host("<族名>", host.the_session());
```

于是步序从"整份器械的全局事实"降成"族内事实"：某族在前面还是一后面，只看它自己的宿主，不看别的族留下什么。

| 探针 | 步数 | 会话从哪来 | 读的是哪一族 |
| --- | ---: | --- | --- |
| `probe_the_state` | 2 | 新宿主，空会话 | `state` 的格子与 `state-cells-shape` 三条形状断言 |
| `probe_the_rows` | 6 | 新宿主，空会话 | `row_model` 两次命中与一次伪造键后的重拼 |
| `probe_the_rig` | 13 | 新宿主，空会话 | `properties`/`handles`/`ik_graph`/`dump_bones`/`model_usage` |
| `probe_the_digest` | 6 | 新宿主，空会话 | `digest`（edit_data 与 viewport_batch）、`content_digest`、`timeline` |
| `probe_the_ledger` | 3 | 新宿主，空会话 | `derived_store` 的账、`derived_store_budget` 把同一个上限再写一次 |
| `probe_the_history` | 16 | 新宿主，空会话 | 史的三个写者、作用域收尾的检查点、撤销与重做 |
| `probe_the_loaders` | 24 | 新宿主，空会话 | `open_session`、`new_project`/`save_project`/`open_project` 两次往返、pin、反证 |
| `probe_the_writes` | 10 | 新宿主，空会话 | 器械自己的视图写者落地、`appearance` 前后对照、店的结算 |

合计 80 步（`instrument done steps=80 failures=0`），比 56 + 史那 16 步 = 72 多出 8 步：digest 与 ledger 两族此前从未被器械读过，这两台探针是新读数。

digest 探针量的四件事：`digest(scope=edit_data)` 的 64 位十六进制就是编辑数据身份（读数和值是一件事，不是两份）；同一份值再读一次还是同一串；`viewport_batch` 这一层没有画面可装配，按名拒绝；`timeline` 的空会话起点、末尾、fps、pin、镜头键数。ledger 探针把 `derived_store` 的 `held_bytes`/`budget_bytes`/`frames_held`/`evidence_slots` 与店自己的格逐条对上，并证明读账不填也不丢；`derived_store_budget` 用当前上限再写一次，读数不变、也没有掉一格。

## 二、`main` 与 `Probe`

`main` 只做三件事：

1. 注册八族（state、rows、rig、digest、ledger、history、writing、loaders）与器械自己的两条算子（`instrument_move_the_cursor`、`instrument_rewrite_the_camera_source`），打印注册表名字；
2. 按固定顺序调 `probe_the_state` → `probe_the_rows` → `probe_the_rig` → `probe_the_digest` → `probe_the_ledger` → `probe_the_history` → `probe_the_loaders` → `probe_the_writes`，每个探针拿自己那一份 `Probe`；
3. 把八份计数加起来，打 `instrument done steps=N failures=M`。

`Probe` 收着共享件：`steps()`/`failures()`/`next_step()`、`check`、`ask`/`ask_with`、`say_store`、`identity_prefix`、`identity_cells`、`text_cell`/`number_cell`/`array_cell`/`truth_cell`、打开与收尾那两行。没有一处全局可变计数器：步数与失败数是 `Probe` 的成员，八份互不相干，某探针红了只在自己那份上记一笔，最后才汇总。

每个探针的两行：

```
probe=state host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=state done steps=2 failures=0
probe=rows host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=rows done steps=6 failures=0
probe=rig host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=rig done steps=13 failures=0
probe=digest host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=digest done steps=6 failures=0
probe=ledger host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=ledger done steps=3 failures=0
probe=history host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=history done steps=16 failures=0
probe=loaders host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=loaders done steps=24 failures=0
probe=writes host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
probe=writes done steps=10 failures=0
```

八条 `host=new` 都是同一台空会话（`models=0 depth=0 cursor=0`）：每台都是探针自己刚造的，前一台的落地、包装载、检查点都留不下来。

## 三、史那段怎么装回

源码是 `4177dddd:tests/the_shadow_tree_runs.cpp` 里"The history's three writers"那一段（该版本 400–474 行）与它依赖的两样：

- `the_edit_data_moves`：器械自己的编辑数据写者，把时间线起点挪一格；`leave_it_alone` 开关把原值交回，用来跑"身份没动"那一支；
- `instrument_rewrite_the_camera_source` 的注册（Internal、一个 `Switch` 参数）。

装回的 `probe_the_history` 先造一台新宿主，再读三个写者各自声明的写面（这条读数 08 的器械有、合并后的 56 步器械丢了，这次一并装回）：

```
face name=push_checkpoint document=no view=no history=yes
face name=undo document=yes view=no history=yes
face name=redo document=yes view=no history=yes
face name=instrument_rewrite_the_camera_source document=yes view=no history=no
```

然后用相对深度与相对游标，而不是旧的绝对 0/1/2：

```cpp
const std::size_t depth_at_start = host.the_session().history().depth();
const std::size_t cursor_at_start = host.the_session().history().cursor();
...
probe.check(host.the_session().history().depth() == depth_at_start + 1, "...");
probe.check(host.the_session().history().cursor() == cursor_at_start + 1, "...");
```

这台宿主今天从 0 起（`say_a_new_host` 已经断言过 depth 是 0），但断言写成"起点 + 1"之后，将来给这台宿主垫一步也不会把读数变成假的。

16 步的读数（与 08 报告里的形状逐条相同）：

```
step=1 history when=start edit=dd3072a728a3c819 depth=0 cursor=0
step=3 history when=after-one-call edit=d527d3e2b1fc7ba6 depth=1 cursor=1
step=5 history when=after-a-value-that-did-not-move edit=d527d3e2b1fc7ba6 depth=1 cursor=1
step=9 history when=in-the-script edit=63823f77150c7919 depth=1 cursor=1
step=10 history when=after-the-script edit=63823f77150c7919 depth=2 cursor=2
step=12 history when=undone edit=d527d3e2b1fc7ba6 depth=2 cursor=1
step=14 history when=redone edit=63823f77150c7919 depth=2 cursor=2
step=16 history when=after-nothing-to-redo edit=63823f77150c7919 depth=2 cursor=2
```

读法照旧：一次调用（3）长一格；同一份值交回（5）不长格；脚本里两笔在脚本开着时不是步（9），收尾只长一格（10）；`undo`（12）把游标移回 1 并交上游标现在指的那份值，深度不变；`redo`（14）回到 2；到顶再 `redo`（16）按名拒绝、什么也没动。

## 四、哪个探针清过存储

存储是进程内一份，但每个探针的会话是自己造的。动过存储的只有三处，都只为自己那一份读数：

1. `probe_the_rows` 开头把 `DerivedStore::RowModelSlot` 清空。它要断言"两次读只拼一次、伪造键后拼第二次"，`builds` 从 0 起才是它自己的计数，不是前一台探针留下的。
2. `probe_the_rig` 开头把 `DerivedStore::RigSlot` 清空，理由同一条：`changes` 从 0 起。
3. `probe_the_writes` 在量上限之前，把上限可以丢的每一格都清空（`profile`、`timeline_end`、`parsed_graphs`、`derived_graphs`、`row_model`、`frames`、`product_evidence`、`rig`）。于是超出上限的只有它自己记的两条笔记本条目，作用域收尾丢的就是这两条，`store when=before held_bytes=513 budget_bytes=161 frames=2` 与 `after held_bytes=161 budget_bytes=161 frames=0` 才是它自己的读数。

没有探针清 `the_state()`：`probe_the_state` 为它那条读数写存盘点与工程路径，`probe_the_loaders` 里的 `open_session` 会把工程路径清掉，但那是装载器自己的产品行为、也是它那条断言的内容，不是器械的清扫。`probe_the_ledger` 把 `derived_store_budget` 写成当前上限（同一个数），不掉一格，也不算清。

## 五、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，`[OK] build/mmdm.exe` |
| 1 | `mise run lint` | exit 0 |
| 2 | `./build/shadow_tree_runs.exe` | exit 0，`instrument done steps=80 failures=0`；八个探针的起止行见第二节 |
| 3 | 红证：把 `probe_the_history` 里那条深度断言改成 `check(false, ...)` | exit 2：`[FAIL] a call that is its own outermost scope pushed one cell`、`instrument done steps=80 failures=1` |
| 3 | 恢复 | exit 0，`instrument done steps=80 failures=0` |
| 4 | `git diff --stat 3c3de4f9 -- src` | 零行 |
| 5 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0 |
| 6 | 本文件 | — |

红证原文（改的是 `probe_the_history` 里 `depth_at_start + 1` 那一条）：

```
117:[FAIL] a call that is its own outermost scope pushed one cell
248:instrument done steps=80 failures=1
249:[FAIL] instrument: 1 step(s) reported failure
```

恢复后：

```
instrument done steps=80 failures=0
```

## 六、卫生

- 文件 875 行（上限 1500）。
- 字符串字面量全英文；没有 CJK；没有 TODO、FIXME 或欠账注释。
- 没进任何档，没登记进 `run_all_collect.py`/`window_ledger.py`；它不是判据。
- 注释只写在"从这一行看不出为什么必须这样"的地方：`Probe` 为什么按探针各持一份计数、`say_a_new_host` 为什么把身份打出来、rows/rig/writes 三处为什么先清自己的格、digest/ledger 两台新探针各量什么、史那段为什么用相对深度。
