# 13: 约束图搬出编辑数据

**What to build:** 模型值里不再有约束图这一段文本，工程文件里也没有对应成员；读一份仍带着这个字段的工程被点名拒绝，不静默丢弃。`build_controllers`、`build_ik_graph`、`ik_graph`、`controller_value`、`set_controller_value` 全部消失——它们各自那点职责已经在 `ik_chains` / `ik_key` / `ik_collapse` 里。凡是拒绝语把用户指向那两条 build 的，一并改写成指向新的门。

**Blocked by:** 10、12

**Status:** resolved

- [x] `--api-json` 里不再有那五个名字；工程文件写出去之后不含图字段
- [x] 读一份带图字段的旧工程：点名拒绝，说的是"图现在是派生的"，并指出是哪个模型
- [x] 从零开始的一条链能走完"看 → 写 → 折"三步，全程没有"建图"这个动作
- [x] 折链、接管、写值都不依赖任何先前的 build 调用；冷启动一样能跑
- [x] 那些把用户指向 build 的拒绝语已经改写；表里不再有它们
- [ ] 算子表版本号已加一；包内 PYTHON-API 里 IK 与控制器那一节整体由表重渲染
  按分工由主线加号与重渲染。本票删了五个名字（四个 visible、一个 internal），构建里的表仍读 `mmdm.api/20`（窗口表 105 条 / 61 visible），本地上次渲染 0 问题、五个名字的那五节都不在了；没有入库的渲染物要改。

## Comments

### 做了什么

- `src/core/edit_values.{h,cpp}`、`src/session/edit_data.{h,cpp}`（改）：`GraphValue` 整条拿掉；`ModelValue` 只剩静态半、动作与记录，它的身份由三个孩子算出来（少了一个）。`graph_of` 随之消失。
- `src/session/edit_data_write.{h,cpp}`、`src/operators/write_gates.{h,cpp}`（改）：`GraphWrite` / `write_graph` / `a_graph_written` 这扇写门删掉——值里没有这一格，就没有写它的门。
- `src/operators/project_file.{h,cpp}`、`loaders_family.cpp`、`writing_family.cpp`、`model_files.*`（改）：`ProjectIkGraph` 与 `ProjectModel::graph` 删掉；写出去的模型成员只剩 identity / reference / transform / motion。读的时候，模型项里只要还有 `ik_graph` 这个成员就当场拒绝，拒绝语点名那个模型的引用路径，并说明"图现在是派生的"（骨架与控制器算出来，`ik_chains` 念出来），请删掉那个成员再打开。
- `src/operators/graph_family.{h,cpp}`、`model_graphs.{h,cpp}`、`src/eval/ik_constraint_graph.{h,cpp}`（删）：两条 build、图的两条读数、图文本的读写与匹配、图那个类型都跟着走；`ik_constraint_controller_name` 搬到 `ik_chains`（约束自己的事），`affected_bones` 变成 `ik_generate.cpp` 内部的静态函数，`ik_goal_kind_name` 落到 `internal_ik`（表与读数还在念它）。`families.cpp` 与 `src/gui/operator_table.cpp` 不再注册这个家族，`src/gui/action_table.cpp` 里那条菜单行也删了。
- `src/operators/rig_family.cpp`、`value_writes.cpp`、`edit_writes.cpp`、`edit_writes_internal.h`、`reading_text.h`（改）：`ik_graph`、`controller_value`、`set_controller_value` 连同它们的答复字段、声明与实现一起删掉；这一族现在只有 pose / handles / model_usage / dump_bones 四条读数。
- `src/operators/derived_store.{h,cpp}`（改）：`parsed_graphs`、`derived_graphs`、`controller_graph` 三格与它们的门、账行、丢弃顺序一起删；留 `chain_plans` 那一格。逐格账 `kTheLedgerVersion` 10 → 11，账上现在 11 行。
- `src/operators/derived_store.cpp`、`world.cpp`、`world_key.cpp`（改）：求值的控制器那一半改为读链计划（`chains_planned_for` 的 derived + generated 约束），与 `ik_chains` / `ik_collapse` 读同一份计划——票 10 报告里"冷启动画面没解、折链已经解了"那处不一致由此收掉。世界那一边的可达骨集合同样按计划算，世界键里不再有图那一叶。
- `src/operators/row_model.cpp`、`src/session/row_model.cpp`（改）：定下"控制器行"这件事——一条链的**目标**已经由那条链的目标行说了，所以不再进"控制器"那一组；组里只剩没有链认领的控制器（极向量，以及任何仍然独立的控制器轨）。一行一份值：极向量在别处没有行可点，目标在别处有链行。

### 判据在哪

模块 `tests/test_101_the_graph_leaves_the_edit_data.py`，六条用例；主脚本跑一台无窗口宿主，冷启动那一条另起一个 `mmdm.exe python` 进程（真正的冷启动，前一段的会话不在）。样板：`arms-without-ik.pmx` + 自己的动作。

- 判据 1：表里那五个名字一个也没有（`ik_chains` / `ik_key` / `ik_collapse` / `delete_key` / `keypose` 还在）；落盘的工程里模型项的成员正好是 `identity, motion, reference, transform`。
- 判据 2：把落盘的工程复制一份、往模型项里塞一个 `ik_graph` 成员，`open_project` 被拒：答复里同时有 `ik_graph`、"derived" 与那个模型的 `arms-without-ik.pmx`。
- 判据 3：从零开始：`ik_chains`（看）→ `ik_key`（写，`written=true`）→ `ik_collapse`（折，`written=true`、`chains>=1`、`solves>=1`），折过之后那一帧 `goal_keys=[]`、`driven=false`，折链压成一步（撤销深度 +1）。全程没有一条 build 调用（表里也没有可调的）。
- 判据 4：冷启动：另起进程打开"还驱着"的那份工程，第 9 帧 `solved=0`、第 10 帧的第一次读就 `solved>=1`、`max_residual<=1e-3`；画面上的腕从第 9 帧到第 10 帧挪了超过 1 个单位（求值读的是计划，不是作者那一帧的 FK）。随后 `ik_collapse`：`worst_replay<=1e-3`、`worst_residual<=1e-3`，再 dump 一次，腕与折之前那一张画面相差不超过 1e-3——"画面与折出来的键是同一个答案"。
- 判据 5：全仓再没有 `build_ik_graph` / `build_controllers` 这两个名字（表、src、脚本都没有）；原先指向它们的那几句拒绝语也改了（链那一族说"这条帧由哪条链驱动、先关再写或折"；控制器那一族说"它的值属于认领它的那条链的目标行"）。
- 判据 6 的读数：逐格账 `version=11`，`held` 里有 `chain_plans`、没有 `parsed_graphs` / `derived_graphs` / `controller_graph`（`dropped` 同理）。版本号与包内文档按分工由主线做。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_101_*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier fast -j 7
counts: cases=240 passed=240 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable

$ build/mmdm_gui.exe --api-json   (Qt 在 PATH)
mmdm.api/20，105 条 / 61 visible，五个名字一个也没有
$ python tools/api_doc 渲：visible problems 0 / internal problems 0，五节都不在
```

判据只落在 Python API 接缝：不读 `src/` 文本、不读时钟；冷启动那一条用"两个进程 + 骨骼转储 + 求值 / 重放那几格读数"判，不靠句子。

### 越界与跨票

- 旧工程一律读不进来这件事要说清：旧构建给每个模型项**无条件**写了一个 `ik_graph`（哪怕 `present=false`），所以这一票之后每一份旧工程都会撞上同一条点名拒绝。这正是"不静默丢弃"的代价：拒绝语告诉用户删掉那个成员再打开，而不是让这份工程带着一段谁也不读的文本进来。
- 模型的身份少了图那个孩子，工程的编辑身份因此变了：同一份内容在新旧两版算出来的 `edit_identity` 不同。这是"值里那一格没了"的直接后果，不是缺陷；判据只用同一版内的比较。
- 控制器行留着，理由是极向量：它没有链行（链只出目标与开关两行），没有控制器行就无处可选、无从抓取（`select_row` 与视口的控制器标记都落在 `selection.controller` 上）。链的目标则从组里挪走，因为它的地址就是那条链的目标行。这一行的身份仍只是"选谁"：写它仍然只能走 `ik_key(goal=… / pole=…)`，`delete_key` 对普通控制器轨仍然按"这一层没有它的写门"拒绝（12 票的口径）。
- `set_controller_value` 没了之后，"写一条控制器轨的值"只剩 `ik_key(goal=… / pole=…)`；旧动作里若有不属于任何链的控制器轨，仍然读得到（控制器行）、抓得到，但写不了——这是表 6.4 的取舍，不是遗漏。
- `dump_bones` / `properties` 读到的就是求值那一半解完之后的那一帧，所以冷启动判据能直接量"画面"；GUI 的实际窗口这一环境没有跑（只跑了窗口程序的 `--api-json` 与它的渲染），真实 MMD 的语义核对（6.7 第二条）仍按 spec 由主线人工跑。
- 没有动 `MMDM_API_VERSION`、`docs/adr/`、`.dsh/wt/clean` 与主检出，也没有碰 Qt 相关文件（`tools/verify_qt.py`、`mise-tasks/fetch_qt.py`、`.dsh/qt`）。
