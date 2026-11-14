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

## 09-now 落地（实测）

- 格：**17 → 13**。删掉的四格：`last_error_`（写 90 处、读 0）、`write_back_`（`AppWriteBack` 类型一并删；答案的 `record` 是唯一来源）、`edit_gestures_`、`the_gesture_is_ours_`。
- 函数声明：**186 → 183**（删 `last_error()`、`last_write_back()`、`the_rows_took_the_write()`）；inline accessor **20 → 18**。
- 手势层数进了 `EditStack`（`begin_a_call`/`end_a_call` + 两格私有状态）：同一事实不再有两份；换项目时不必把层数清零，旧栈随旧层一起走。
- 行模型随写挪动进了 `SessionCache::RowModelSlot::the_value_moved_to`；`AppSession::take_the_edit` 只余转交与一次存储调用。
- 判据改动：`test_148` 的 ALLOWED_FACE 删两行（`last_error()`、`last_write_back()`）。
- 读数：fast **1489**、self-test **398**，与基线一致（净 0，删掉的两行属于编译清单、不是用例）。
- 仍未达成：会话的成员是 13 格而不是三份值；`TimelineSession::take_the_edit` 仍把 delta 记进撤销栈（票 10）。余下 13 格按上面的去处表走 07/11/14。

## 落地点那一层（实测）

`AppSession::take_the_edit` 只是一个立面：它转交给当时那一份文档，再替行模型记一笔。落地点从来不是它，是文档自己的两个入口。于是：

- `AppSession` 不再实现 `mmdm::LandTheEdit`，`take_the_edit` 声明与定义删除（函数声明 **183 → 182**）。
- `SessionHost::the_landing_pad()` 与 `HostSessionLender::the_landing_pad()` 交出去的是 `session_.timeline_session()`；`SessionHost::call` 也走这一处；`app_session_keys` 那两条直接落地的路改成 `land(timeline_session())`；`test_405` 的探针同理。
- 行模型那一笔进了 `TimelineSession::take_the_edit`：知识仍在存储里（`RowModelSlot::the_value_moved_to`），落地点只按顺序喊它一声。
- 落地点是「这一次调用开始时那一份文档」：换文档的那条调用不交编辑数据（交编辑数据的几条都够不到会话），所以没有一条路会在换人之后落地。这条今天没人用判据守着，靠调用面：写编辑数据的算子收的只有值，换文档的算子只交答案。

