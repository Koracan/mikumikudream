# 09: 会话只剩三份值与两个落地点

**What to build:** 会话的数据成员正好是编辑数据、视图、编辑史。其余格子按明确去处搬走或删掉：宿主事实去宿主，工程层去宿主，借条机器删除，随写记账删除，派生格去派生存储。会话对外的面只剩三份值的读与两个落地点。

**Blocked by:** None（切到 09-now：只做不依赖 07 的那四格）

**Status:** ready-for-agent

- [ ] 普查：会话的成员正好是那三份值（判据要能红：加一格就红）
- [ ] 读数：会话类型上不属于三份值的方法数为零
- [ ] 落地点只有两个，且它们除了「把新值接下」不做别的事（原文说明行模型那一类去了哪里）

## Comments（实测普查 @ (s        ) => Q + s + Q7e2ef915(s        ) => Q + s + Q）

`AppSession` 头 836 行、自身数据格 **17 个**、函数声明 186 条（20 条是 inline accessor）。三份值的真身在 `TimelineSession`（`edit_`/`view_`/`undo_stack_`），由 `ProjectLayer` 持有，`ProjectLayer` 由 `AppSession::the_project_` 持有。落地点实测 **2 个函数**：`TimelineSession::take_the_edit`（11 处调动）、`take_the_view`（29 处）——"只有两个落地点"成立，但"只有门能调它们"**不成立**。

这一票切成 **09-now**（不依赖 07 的格子）与剩余（在 07/11/14 里做）：

- 删 `last_error_`（写 90 处、读 0 处；唯一"读者"是 `test_148` 的 ALLOWED_FACE 清单）；
- 删 `edit_gestures_`/`the_gesture_is_ours_`，层数并进 `EditStack`（同一事实今天有两份）——与票 10 相邻；
- 落地点只接值：`the_rows_took_the_write` 搬进派生存储的 row slot（它的键比较本来就在那儿）；
- 删 `write_back_`：它是 `AppOutcome::edit_*` 的副本，`session_executor` 改成只读 `result.record`。

余下 13 格逐格写明去处与主人：`host_`/`profile_choice_`/`physics_profile_`/`render_device_`/`the_device_was_asked_`/导出四格 → 票 14；`derived_` → 11/12/13；`borrow_`/`the_project_` → 07 与 14；`carried_` 的"最后一句判词" → 14。

票面"成员正好三份值"这条**标成未达成**，不许偷偷算过；没保证的就写"没人保证，靠看"。

