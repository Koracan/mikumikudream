# 18: 手势现场搬出会话，随调用传回

**What to build:** 拖动与按键的现场（按下在哪、拖到哪、抓的哪几根、候选种子、这一跑算到哪一帧）不再住在会话上：窗口握着它，每次调用把它作为参数传回来。会话据此一次写完视图与编辑数据，手里不留任何"正在拖"的痕迹。

**Blocked by:** 02

**Status:** resolved

- [x] 会话上不再有按下/拖动/松手现场：`transform_`、`drag_start_`/`drag_parent_world_`/`drag_bones_`/`drag_main_`/`drag_controller_`、`drag_spec_`/`drag_armed_`/`grab_spec_`/`grab_mode_`/`grab_armed_`/`dragging_`、`gesture_group_`/`candidate_seed_*`、`site_`、`request_`、`evaluated_frame_` 全部不存在，写点只剩 `take_the_view` 与 `take_the_edit`
- [x] 现场是一个纯值：一次按键或一次拖动带着它进来（起点、当前点、抓到的骨与控制器、模式、本跑算到第几帧），会话不保存它，下一次调用拿到的是调用者给的那一份
- [x] 拖动与播放的行为与今天一致：拖动期间每显示帧一拍、不动编辑数据，松手才落笔（`test_192` 不动）
- [x] 中途中止、撤销、换文档都不留现场：下一次按下之前，任何一次调用都读不到"上一次拖到哪儿"
- [x] 判据能红：把现场搬回会话一格（或在松手之后不清它），至少一条判据红，原文进报告

## Comments

来源：票 03 第二遍的分组报告 —— S12–S18 那一组（会话层 21 行里最大的一块）不是"读视图"能了结的，要把 press/move/release 换成"窗口持手势值、随调用传回"的契约，当时没有对应票，这里补上。

## Comments

落地（`mig/gesture` `f19e0c5c`，并入 main `5b7ce9a7`）：现场成为一块纯值 `GizmoGesture`（`src/session/gizmo_gesture.h`），会话上 28 格全删，`GizmoSession` 只剩 6 个成员；63 处声明/定义改成收 `GizmoGesture &`。判据 `test_424`（五臂：Esc、丢候选、撤销、新建工程、松手），反证把状态机搬回会话一格即红（`discard: a drag is still held open after it ended (dragging True): the scene outlived the call that ended it`）。顺带修掉两个真漏：撤销与丢候选都不清旧 `dragging_`。

裁定（领队）：**这份值住在宿主（`SessionHost::gesture_`），不是窗口控件**。票面写"窗口握着它"是为了说"会话不握"；但控制端口、`mmdm python`、`run_gizmo_session` 这些无窗口宿主也必须有一份，而窗口会死、宿主活得更久。所以实现里"窗口"读作"宿主 + 窗口读它"，票面那句话按这条改。`site`/`frame`/`evaluated_frame` 三格留在值里也认：它们是"这一次调用的现场"，与"这一条手势"共用一个形状比多一个参数包更省。
