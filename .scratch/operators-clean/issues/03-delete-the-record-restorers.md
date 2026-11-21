# 03: 删掉两条"恢复历史记录"的算子

**What to build:** `motion_restore_record` 与 `motion_restore_morph_record` 消失。"把一个键退回上一次的样子"由 `undo` 负责，"删掉一个键"由骨头、morph、镜头三道对称的删除门负责。删完顺带把只服务于它们的历史取值与文案收干净。

**Blocked by:** 02（morph 的删除门要先在，否则 `delete_key` 的 morph 行无处可去）

**Status:** resolved

- [x] `--api-json` 里不再有这两个名字；调它们得到"没有这个名字"
- [x] `delete_key` 删一个 morph 键成功，走的不是"恢复历史"那条路
- [x] `undo` / `redo` 的答复与今天一致；历史里不存在这两条算子留下的痕迹
- [x] 只剩一个写镜头键的实现还在用镜头键写入那段代码时，它被保留；没有调用者的部分一并删掉（见 Comments：这句随 01 落地，本票核过今天的形状，删了 0 行）
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：由主线在合并时处理。

## Comments

### 做了什么

- `src/operators/record_writes.cpp`：删掉 `record_put_back`、`morph_record_put_back` 两条实现，连同只服务于它们的 `recorded_value_refused`、`write_restored_bone_data`、`write_restored_morph_data`、`bone_track_dropped_if_empty`，以及两个 `decltype` 别名与四条 `static_assert`；顺带去掉四个因此没有用处的 include。
- `src/operators/edit_writes.cpp`：删掉两条注册与它们各自的 `rules_of_call`（`motion_restore_record_rules` / `motion_restore_morph_record_rules`）。
- `src/operators/edit_writes_internal.h`：删掉 `RecordedKey`、`recorded_value_refused`、两条门的声明、两个答复写入器、`bone_track_dropped_if_empty`；门那一段的计数从十三改十一。
- `morph_track_dropped_if_empty` 留着：02 的 `morph_key_taken_away` 还在用它（`delete_key` 的 morph 行也经过它）。
- `tests/test_52_the_readings_the_door_answers.py`：删掉两条恢复门的四个臂（两次拒绝、一次恢复骨头键、一次恢复 morph 键），换成一次 `motion_set_morph_key` + 一次 `motion_delete_morph_key`，那段"写一笔然后删掉"的编排照旧。
- `tests/test_93_the_record_restorers_are_gone.py`：新判据（5 个用例）。

动手前核过"删掉最后一条键时轨道怎么办"没有第二条路依赖这两个函数：`bone_track_dropped_if_empty` 今天只有 `record_put_back` 一处调用（骨头删除门本来就不带走空轨道），`morph_track_dropped_if_empty` 的另一处调用者是 02 的 `morph_key_taken_away`，所以前者随门走、后者留。

### 判据在哪

`tests/test_93_the_record_restorers_are_gone.py`，一台无窗口宿主（每次请求一层作用域，于是一次调用就是一步）+ 表读取，五个用例：

1. `test_the_two_names_are_not_in_the_table`：`--api-json` 里两个名字都不在。
2. `test_calling_one_is_like_calling_a_name_that_never_existed`：在脚本里调这两个名字与调一个从没有过的名字，抛的是同一个异常类型、同一个 `exit_code`，且不是 0。
3. `test_deleting_a_morph_key_is_one_step_and_undo_brings_it_back`：设一条 morph 键 → `select_key` + `delete_key`，删完的 `edit_identity` 等于设键之前那一份；`undo` 落到的 `edit_identity` 等于设键之后那一份；`redo` 又回到删完那一份。删键是它自己那一步，历史里没有第二步垫在底下。
4. `test_undo_and_redo_still_answer_the_same_cells`：两条门的答复字段名与今天相同（`action` / `label` / `landed_identity` / `undo_depth` / `undo_cursor` / `landed`），且答复里的 `landed_identity` 就是调用后读到的那一份。
5. `test_delete_key_and_the_door_land_the_same_value`：两条路各自从同一份值出发删同一个键，`edit_identity` 逐字节相等（02 那条判据继续成立）。

```
mise run test --tier fast --pattern 'test_93*' -j 7
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=189 passed=189 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

表：`mmdm_gui.exe --api-json` = `schema mmdm.api/11`，111 条算子 / 62 visible（合并后 113/64，减这两条正好 -2/-2）。命令行：`mmdm.exe motion_restore_record` 与一个从没有过的名字都是退出码 2、同一条"没有这个名字"的拒绝语；退出码 3 是另一件事——那是"这个名字是算子、不是命令行的动作"（例如 `mmdm.exe delete_key`）。票面括号里写的 3 与今天的前端不符，本票没有改前端的退出码，判据按"与从没有过的名字不可分辨"来写。

### 越界与跨票

- 票面第 4 条（镜头键写入那段代码）随 01 一起落地，本票核过、无残留：01 删掉的是 `motion_set_camera_key` 这个**名字**；今天镜头键的写入仍是两份实现——`camera_set_key` 自己的 `camera_key_that_lands`，和 `edit_camera` 与 `keypose` 共用的 `camera_key_written`（05 票才删它）。两者共用同一个写门 `a_camera_key_written`，没有只为被删名字存在的代码，所以本票在这里删了 0 行。
- 两个答复写入器（`written` / `action: removed` / `file_record` 那一套）随门一起消失，没有别的答复沿用它：`motion_set_key` / `delete_key` 那一套写的是 `written` / `action` / `translation` / `rotation` / `keys_left`，与它们无关。
- `undo` / `redo` 的答复里没有 `landed` 这一格（只有 `landed_identity`），而表里的 `data` 字段把它列进去了：那是表声明取了两条分支的并集（拒绝时写 `action` + `landed=false`），不是本票改出来的，也没在本票里动。
- 包内 PYTHON-API 与版本号由主线渲染/加一。
