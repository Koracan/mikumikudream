# 02: morph 有自己的单键删除门

**What to build:** 一条与骨头、镜头对称的单键删除门：给 (morph, frame)，删掉那一帧的 morph 键，其余键一个不动；删掉的是最后一条键时整条轨道随之消失。`delete_key` 的 morph 行改走这条门，不再经过"恢复历史"。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 新算子 `motion_delete_morph_key` 出现在表里且可见；参数是 `morph` 与 `frame`；答复是 `morph` / `frame` / `keys_left` 三格（与 `motion_delete_key` 的 `bone` / `frame` / `keys_left` 同形，只把主语换成 morph），`keys_left` 说还剩几条键。
- [x] 同一帧没有键时它点名拒绝（退出 1，不是 no_op 也不是 0），拒绝语里报自己的名字、这条轨道有几条键、相邻的两帧在哪。
- [x] 删掉最后一条键后整条 morph 轨道消失：值回到这条轨道存在之前的那一份（`edit_identity` 逐字节相等），答复的 `keys_left` 是 0。
- [x] 选中一个 morph 键再 `delete_key`，与直接调新门落在同一个值上（`edit_identity` 相等），答案的 `keys_left` 也相同。
- [x] 骨头与镜头那两道删除门的答复形状没有被顺手改掉：`motion_delete_key` 仍是 `bone` / `frame` / `keys_left`，`motion_delete_camera_key` 仍是 `frame` / `keys_left`，两条对不存在的键仍拒绝。
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：版本号与包内文档由主线在合并时处理。

## Comments

### 做了什么

- `src/operators/record_writes.cpp`：新增 `morph_key_taken_away`（这条轨道唯一的删除实现：写门删掉那一帧，轨道空了就整条带走）、`morph_key_deleted`（这条门：模型、morph 名、帧的判词，歧义拒绝，然后调上面那一个），以及答复的写入器 `write_deleted_morph_key_data`。与 `motion_delete_key` 的判词逐句对齐（没有键时报这条轨道几条键与相邻两帧、一帧上多于一条记录时拒绝而不是替人挑）。
- `src/operators/key_writes.cpp`：`delete_key` 的 morph 行改成调 `morph_key_taken_away`（原来直接调写门再补一次"空了就丢轨道"，两份代码各自成句）。于是两条路是同一处实现，逐字节相同。`delete_key` 那条"这一层有三个写门"的拒绝语里，morph 那半从 `motion_restore_morph_record` 改成 `motion_delete_morph_key`。
- `src/operators/edit_writes.cpp`：注册 `motion_delete_morph_key`（visible，参数 `morph` / `frame`，答复三格）；`delete_key` 的 summary 里 morph 那一半也跟着改。
- `src/operators/edit_writes_internal.h`：三条声明，门那一段的计数从十二改十三。
- `tests/test_92_a_morph_key_has_its_own_delete_door.py`：新判据（6 个用例）。

没有碰 `motion_restore_morph_record`：它还在，03 票才删。本票只是让删除不再经过它——事实上 `delete_key` 的 morph 行在本票之前就已经直接调写门（summary 与拒绝语还说着恢复门，那两句是过期副本，这次一并改成事实）；本票把它和新的门收进同一处实现。

### 判据在哪

`tests/test_92_a_morph_key_has_its_own_delete_door.py`，一个脚本（`build/mmdm.exe python`）+ 表读取，六个用例：

1. `test_the_door_is_in_the_table_and_visible`：表里恰好一条、visible、参数 `morph:text:1` / `frame:integer:1`、答复字段 `morph` / `frame` / `keys_left`。
2. `test_one_key_goes_and_every_other_stays`：两帧有键时删一帧，`row_model` 的 morph 行 `key_frames` 从 `[10, 20]` 变成 `[20]`，答复 `keys_left=1`、`morph` 与 `frame` 是点名的那一对。
3. `test_a_frame_with_no_key_is_refused_by_name_and_writes_nothing`：没有键的那一帧与模型不带的 morph 名都拒绝，且 `edit_identity` 一动不动。
4. `test_the_last_key_takes_the_whole_track_away`：删掉最后一条键答复 `keys_left=0`，并且 `edit_identity` 等于这条轨道存在之前的那一份——整条轨道真的不在值里了，不是留了一条空轨道。
5. `test_the_selected_key_and_the_door_land_the_same_value`：`select_key` + `delete_key` 与直接调门，`edit_identity` 相等、`keys_left` 相等、剩下的是另一帧。
6. `test_the_bone_and_camera_doors_kept_their_answer`：两道老门的答复字段名与今天相同，且对不存在的键仍拒绝。

跑过的命令与读数：

```
mise run test --tier fast --pattern 'test_92*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=184 passed=184 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

表：`mmdm_gui.exe --api-json` = `schema mmdm.api/10`，113 条算子 / 64 visible（合并后 112/63，加这一条正好 +1/+1）。

### 越界与跨票

- "最后一条键带走整条轨道"这一格，骨头那道门今天并不这么做：`motion_delete_key` 删掉最后一条键后值里留着一条空轨道（实测 set+delete 之后 `edit_identity` 回不到设键之前），本票没有顺手改它——票面只要求那两道门的答复形状不动。三条门因此在"空轨道"上不一致：morph 带走，bone 留下（camera 是场景一格，没有轨道这回事）。要统一，得单开一条把 `bone_track_dropped_if_empty` 接进 `motion_delete_key`，那会改骨头门的值与撤销身份，不在本票射程。
- 歧义（同一帧多于一条记录）这条判据没造出实例：现有 fixture 里没有同一帧两条 morph 记录的运动，造一份要新 fixture。代码路径与 `motion_set_morph_key` 的同一条判词共用；本票只在代码里对齐，没写成判据。
- `delete_key` 的 morph 行现在也走新门的歧义检查（以前没有）：同一帧有两条记录时它整笔拒绝，而不是让写门挑一条。这是"与骨头那道门对齐"的一部分，方向上是收紧，没写判据。
- `motion_restore_morph_record` 与它那两条规则还在（03 票删）；本票没动它们的文案。
