# 28: 上一句判词搬宿主，`finish()` 变成一个自由函数

**What to build:** 把 `AppSession::carried_` 那 12 格（"最后一句判词"）搬到宿主；`finish()` 因此只剩一次公开读数 + 一次纯格式化，变成一个落在会话之上的自由函数。八个编辑动作体随之能整体搬走——不用 `friend`、不开转发口。

**Blocked by:** 14（C 之后）

**Status:** ready-for-agent

这是票 14 的 D 的第一步。实测（票 14 在主干 `bb43913f` 上跑出来的）：

- `begin()`：只写 `outcome.command` / `outcome.action` 两格，不读会话任何一格 → **不是卡点**，可变成值头里的自由函数。
- `finish()`：三件事 —— (a) `outcome.state = state()`（`state()` 已公开）；(b) `outcome.log_line = "[OK|FAIL] command: message | " + describe_state(state)`（`describe_state` 是一支纯格式化）；(c) 往 `carried_` 写 12 格（generation/notes/product_summary/export_progress/file_path/file_source/file_from_queue/log_line/status/message/help_kind/help_payload/view_nav）。
- 八个编辑动作体的私面依赖（脚本量出来的）：`delete_key` / `camera_set_key` / `edit_camera` = 只有 `begin()+finish()`；`hold_morph_weight` / `collapse_controllers` / `set_controller_value` = 再加 `the_model_this_call_names`；`edit_pose` = 再加 `fill_edit` / `selected_bone_name`；`keypose` = 再加 `candidate_morph_names` / `finish_the_camera_key`。
- 结论：**八个里有四个的全部障碍就是 `finish()` 一个函数**。

- [ ] `carried_` 12 格搬宿主（它的读者是谁、搬到哪里，逐格列）
- [ ] `finish()` 变成自由函数；`begin()` 同理
- [ ] 四格"只有 begin+finish"的动作体先搬（`delete_key` / `camera_set_key` / `edit_camera` + `edit_pose`）
- [ ] 会话上 `carried_` 归零、`begin`/`finish` 归零（给 `grep` 原文）
- [ ] radical：判据只许改读数点，不许改期望值；"上一句判词"那条读数仍由原判据守着（列名字）
- [ ] 三样绿 + 整档 1629；件数净增减 ≤ 0

## Comments

来源：票 14 的 D 明写做不到，卡点是会话私有的 `begin()`/`finish()`；`friend` 与公开转发口都被明令禁止。这一票把 `finish()` 的第三个职责（写判词）搬出会话，卡点因此消失。

