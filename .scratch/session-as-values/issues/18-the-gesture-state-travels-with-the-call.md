# 18: 手势现场搬出会话，随调用传回

**What to build:** 拖动与按键的现场（按下在哪、拖到哪、抓的哪几根、候选种子、这一跑算到哪一帧）不再住在会话上：窗口握着它，每次调用把它作为参数传回来。会话据此一次写完视图与编辑数据，手里不留任何"正在拖"的痕迹。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 会话上不再有按下/拖动/松手现场：`transform_`、`drag_start_`/`drag_parent_world_`/`drag_bones_`/`drag_main_`/`drag_controller_`、`drag_spec_`/`drag_armed_`/`grab_spec_`/`grab_mode_`/`grab_armed_`/`dragging_`、`gesture_group_`/`candidate_seed_*`、`site_`、`request_`、`evaluated_frame_` 全部不存在，写点只剩 `take_the_view` 与 `take_the_edit`
- [ ] 现场是一个纯值：一次按键或一次拖动带着它进来（起点、当前点、抓到的骨与控制器、模式、本跑算到第几帧），会话不保存它，下一次调用拿到的是调用者给的那一份
- [ ] 拖动与播放的行为与今天一致：拖动期间每显示帧一拍、不动编辑数据，松手才落笔（`test_192` 不动）
- [ ] 中途中止、撤销、换文档都不留现场：下一次按下之前，任何一次调用都读不到"上一次拖到哪儿"
- [ ] 判据能红：把现场搬回会话一格（或在松手之后不清它），至少一条判据红，原文进报告

## Comments

来源：票 03 第二遍的分组报告 —— S12–S18 那一组（会话层 21 行里最大的一块）不是"读视图"能了结的，要把 press/move/release 换成"窗口持手势值、随调用传回"的契约，当时没有对应票，这里补上。
