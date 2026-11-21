# 04: 空文档只有一个门

**What to build:** `open_session` 消失，`new_project` 成为唯一的"开一份空文档"的门，并收一个可选的 `camera_aspect`（不给时与今天逐字节相同）。于是这个格不失去写门，表上也不多一条名字。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] `open_session` 从表里消失；调它得到"没有这个名字"
- [x] 不带参数的 `new_project` 答复与今天逐字节相同（instances / camera_keys / start_frame / max_key_frame / profile / physics）
- [x] `new_project(camera_aspect=…)` 在这个格上落值，答复能读到它；一个不是宽高比的数（0 或负）被点名拒绝
- [x] 新开文档后沿着用户能走的路读到那个宽高比（工程文件里那一格）与调进去的值相等
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染。没做：由主线在合并时处理。

## Comments

### 做了什么

- `src/operators/loaders_family.cpp`：`new_project` 收一个可选的 `camera_aspect`（大于 0 的数；0、负数与 NaN 都点名拒绝，拒绝语只说自己的名字），它进 `empty_project_of_this_run` 的宽高比那一格；答复只在调用点名了这一格时才多出 `camera_aspect`，所以不带参数的那一次答复与今天一字不差。
- 删掉 `open_session`：它的注册、`session_this_call_names`、`SessionShape` 与 `shape_this_call_names`、`empty_session_of`、`write_opened_session_data`、两条 `static_assert`，以及只有它读的 `kTheNoPhysicsSpelling`。
- 仓库里所有 `open_session` 的调用点改到用户能走的路：`start=0` 的那十几处直接换成 `new_project`；`start=10` 与 `start=__START__` 跟一次 `set_start_frame`；`profile="none"` 跟一次 `set_profile`；`test_81` 里那条"不再收钉住末尾的参数"的臂换成 `new_project(end=30)`（仍然是"没有这个参数"的拒绝）。
- `tests/test_98_one_door_for_an_empty_document.py`：新判据（5 个用例）。

### 判据在哪

`tests/test_98_one_door_for_an_empty_document.py`（`build/mmdm.exe python` 一份脚本 + 表读取，不占窗口）：

1. `test_open_session_is_not_in_the_table`：`--api-json` 里没有 `open_session`，`new_project` 在。
2. `test_calling_it_is_like_calling_a_name_that_never_existed`：调它与调一个从没有过的名字，抛同一个异常类型、同一个 `exit_code`（今天这条路上是 2），且不是 0。票面此处写的"退出码 3"仍是那处笔误：3 是"这个名字是算子、不是命令行动作"，"没有这个名字"是 2。
3. `test_a_call_that_names_no_aspect_answers_exactly_the_same_cells`：答复恰好是 `{instances: 0, camera_keys: 0, start_frame: 0, max_key_frame: 0, profile: "stable", physics: true}`，没有 `camera_aspect` 这一格；落盘的工程里 `viewport.camera_aspect == 1.6`（空文档自己的那一份）。
4. `test_a_named_aspect_is_the_one_the_new_document_holds`：答复是上面那六格加 `camera_aspect: 1.5`；工程文件的 `viewport.camera_aspect` 是 1.5；两份工程（不带参数 / 带 1.5）把这一格抹掉之后逐格相等——带参数那次没有顺手改别的格子。
5. `test_a_number_that_is_not_a_width_over_height_is_refused_by_name`：0 与 -1.5 都被 `new_project: refusing: …` 拒绝，且被拒之后文档一动不动。

跨一次合并窗口的旁证：在合并前的 main 上（`../mikumikudream/build/mmdm.exe`）跑同一份脚本，不带参数的答复与新建出来的文档都与我这一版逐字节相同（同一份 `edit_identity`：`6dc8842b…`），而那一版还没有 `camera_aspect` 参数。

```
mise run test --tier fast --pattern 'test_98*' -j 7
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier fast -j 7
counts: cases=212 passed=212 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --tier self-test -j 7
counts: cases=385 passed=385 failed=0 errored=0 skipped=0 unknown=0 => green

mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

表：`mmdm_gui.exe --api-json` = `schema mmdm.api/15`，110 条算子 / 62 visible（`open_session` 走的是 internal，所以可见数不变，总数 111 → 110）；`new_project` 的参数是 `camera_aspect`，答复字段多出那一格。

### 越界与跨票

- `open_session` 还收 `start` / `substeps` / `profile` 三格：`start` 与 `profile` 有用户门（`set_start_frame`、`set_profile`），`test_81` / `test_87` / `test_88` 的调用点就改走那两条；`substeps` 没有别的算子门，本票没有为它新开名字——今天仓库里没有一处调 `open_session(substeps=…)`，所以没有调用点失去门。若将来要写这一格，那是 `set_profile` 那边的票。
- `edit_identity` 不随 `viewport.camera_aspect` 变（实测：带 1.5 与不带的那份值同一个身份），所以"文档值变了"只能从工程文件那一格判，判据就是这么写的（也说明这一格不是编辑数据的历史身份的一部分）。
- 09/10 那几张票如果还要动 `new_project` 的形状，`test_98` 的第三、四条判据是那道闸。
- 包内 PYTHON-API 与版本号由主线渲染/加一。
