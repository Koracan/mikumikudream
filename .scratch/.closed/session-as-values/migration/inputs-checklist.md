# 输入的迁移清单

一层一行，层下面是它的批；指针是账本自己的行号区间，逐行落点与理由都在那一段里。

勾选规则：一段的行为落进 main、判据绿，就把那一段勾掉；部分落地不勾，在行末写还差什么。

- [ ] 一、会话层 · `inputs.md:21-786`
  - [x] 批 02：会话层的两份输入与写门、撤销史、存盘点 · `inputs.md:23-131` · 已完成（批 02）：101 行 = 已迁 80 / 按决定保留 13 / 接票 10 号 8 / 仍缺 0
  - [ ] 批 03：算子层与前端 · `inputs.md:132-160` · 收官：101 行 = 已迁 59 / 未迁 38 / 表已过期 4；38 行逐行等谁见票 03 第三遍那一段。24a 落了 O19、F40、F42（按「端口只认识口与那一份借条源」这一读法）与 F44：63 / 34 / 4；O21 只落了可选票那一半，仍在未迁；逐行与锁死关系见票 24 第一遍
  - [x] 批 04：派生键与作用域收尾 · `inputs.md:161-195` · 已完成（批 04）
  - [x] 批 05：世界成为资源 · `inputs.md:196-224` · 已完成（批 05）
  - [x] 批 07：按算子组改成 writes · `inputs.md:225-243` · 已完成：声明那一格是 `writes`，调用点全部落在两种上下文上（只读实现收 `const ReadingContext &`，会写的那一条收 `WritingContext &`；`InteractionContext` / `const_cast<AppSession>` / `SessionLibraryDoor` 零声明者）；迁移期两格只剩 `it_may_write`，为什么留给票 10 见 writes-checklist 那一段（批 07）
  - [x] 批 08：实时预览拍化 · `inputs.md:244-260` · 已完成（批 08）
  - [x] 批 09：渲染帧与诊断 · `inputs.md:261-285` · 已完成（批 09）
  - [x] 批 10：删旧路 · `inputs.md:286-303` · 已完成：10 行全落。第一遍落了 `note_the_scope_closed` 那一刀、`reevaluate_at_the_live_frame`、`AppSession::refresh_after_edit` 那条公开的门、`move_the_model` 手清两格、`go_to` 的 `scratch_`、`clear_gesture_override` 的 republish 与 `drop_the_gesture`（账本批 02 的 B 五行与 E 三行都在里面）；第三遍把 293–297 那五行也删了（票面把它们归成四条）：`the_world_and_the_cursor_text`（连它读的 `standing_of`/`the_frame_is_cached`）、`set_named_frame_checks` 与 `named_frame_checks_`、`the_load_is_finished_` 与 `finish_the_load`/`check_the_injected_frames`、`inject_world_input_*` 与 `apply_world_input_injection`、`hand_the_batch_in` 与 `handed_batch_`；最后两行（298、299：画面那一族）由票 22 收成一处：`AppPictureInHand` 一格加 `assemble_the_view` 一条门，`the_view_of_this_call` 与口上"这一次已经取走"那一格删掉
  - [ ] 覆盖清单（会话层） · `inputs.md:304-786`
- [ ] 二、算子层 · `inputs.md:787-912`
  - [ ] 与会话层账本的分工 · `inputs.md:789-912`
- [ ] 三、前端 · `inputs.md:913-1082`

