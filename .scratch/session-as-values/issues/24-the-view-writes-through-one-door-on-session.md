# 24: 算子写视图只经 Session 上的门，口不自己造上下文

**What to build:** 参写视图的算子（帧、选择、候选、撤销、播放、指针与按键那几族）只经 `Session` 上那一道写视图的门落到 `take_the_view`，不许再经 `SessionRows` 这样的 `friend` 直接调会话；口也不再自己造上下文（`SessionBorrow::borrow` 那一处），上下文由宿主在借出时落一次。

**Blocked by:** 03

**Status:** open

- [ ] 票 03 表里这 17 行归零：S2 `run_set_frame`、S3 `run_select_bone/run_pick/run_select_model`、S4 `run_undo/run_redo`、S6 `run_discard_candidate_pose/run_step_frame`、S19 `the_operator_session_/playback_runs_`、O4 `begin/end_an_edit_gesture`、O11 `OperatorDoor::call`、O12 `run_the_call`、O19 `SessionBorrow::borrow`、O21 `SessionBorrow`、F7 `the_session_of`（22 行）、F26 `a_gesture_is_in_the_way`、F30 `run_the_view_mouse`、F31 `run_the_gizmo_mouse`、F32 `run_the_viewport_key`、F40 `SessionHost::SessionHost`、F44 `clear_the_running_one_and_the_queue`；另加 F42 的 `use_the_session/use_the_session_lender/session_for_cancel`
- [ ] `ReadingContext` 不再带 `const Session &`：视图与派生存储都随调用进来（票 03 第三遍点名的那条"最可能被推翻"，这里裁定为**随调用进来**）
- [ ] 类型级：不写输入的调用拿不到可写输入（票 07 那一框的第二半）——`static_cast<AppSession &>(const_cast<Session &>(…)` 那条两步路也要关死，判据是它编不过
- [ ] 判据：拖动/播放/撤销的行为与今天逐条相同（192/197/278/413 原样绿），且 `the_session_of` 归零

## Comments

来源：票 03 第三遍，17+1 行。这一票同时收掉票 07 留下的两框（类型级拒绝的洞与 6 处 `static_cast<AppSession &>`）。
