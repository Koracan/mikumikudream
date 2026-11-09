# 可写面的迁移清单

一个面一行，面下面是它的组；指针是账本自己的行号区间，每条算子的可写面与调用点都在那一组里。

勾选规则：一组的声明与调用点都落进 main、判据绿，就把那一组勾掉；部分落地不勾，在行末写还差什么。

- [x] 一、读输入、一份都不写 · `writes.md:30-127`
  - [x] G1 编辑数据与视图的读数（空集，07） · `writes.md:32-57` · 批 07：17 行的声明与调用点都落在两种上下文上（`const_cast<AppSession>` 与 `the_session(ticket)` 都已删）；还差读数另一半仍从会话取派生存取（04/09），其中 handles / properties / evidence / digest / ik_graph / controller_value / appearance 七条的命令在会话那一侧还不是 const，于是它们收可写的那一半（批 04、09）
  - [x] G2 一次跑的诊断账（空集，09） · `writes.md:58-79` · 批 07：13 行的声明与调用点都落在两种上下文上；还差导出作业与这几本账仍住在会话上（09）
  - [x] G3 窗口自己的格子与问答（空集，07） · `writes.md:80-102` · 批 07：14 行的声明与调用点都落在两种上下文上；`console` / `help_usage` / `help_about` / `close_window` 那四句会话账仍由这几条写（10）
  - [x] G8 出口：读输入、写外部字节（空集，07） · `writes.md:103-116` · 批 07：5 行的声明与调用点都落在两种上下文上；`dump_bones` / `export_baked_vmd` 要的这一刻姿态仍只从会话的求值器来（09）
  - [x] G9 可复现的图（空集，09） · `writes.md:117-127` · 批 07：2 行的声明与调用点都落在两种上下文上；画面仍从会话要（09）
- [x] 二、写视图 · `writes.md:128-188`
  - [x] G4 视图的写（{view}，07） · `writes.md:130-150` · 批 07：12 行的声明与调用点都落在两种上下文上；游标、选择、候选仍住在会话的三格里（02/03）
  - [x] G11 输入算子：一次点击或一次按键（07） · `writes.md:151-171` · 批 07：12 行的声明与调用点都落在两种上下文上；控件与手势现场还在会话上（03/18）
  - [x] G10 一拍一次（08） · `writes.md:172-184` · 已完成（批 08）
  - [ ] G12 删旧路（0 行） · `writes.md:183-190` · 未开工（等 10）（批 10）
- [x] 三、写编辑数据 · `writes.md:189-252`
  - [x] G5 写编辑数据：动作叶、形态叶、镜头轨、控制器轨、顺序与身份（{document}，07） · `writes.md:191-226` · 批 07：27 行的声明与调用点都落在两种上下文上（`SessionLibraryDoor` 已删，写的那一行由声明表交进会话那一份）；装载、存盘与撤销仍要一份 `AppSession`（02）
  - [x] G6 撤销与重做（{document, view}，07） · `writes.md:227-235` · 批 07：2 行的声明与调用点都落在两种上下文上；撤销史仍是会话的成员（02）
  - [x] G7 会话那一份值本身（{document}，07） · `writes.md:236-244` · 批 07：2 行的声明与调用点都落在两种上下文上；`open_session` / `set_profile` 落的仍是会话的请求那一格（03）
  - [x] G13 世界成为资源（空集，05） · `writes.md:245-252` · 已完成（批 05）

## 这一遍留下的那一格

`OperatorCallEvent::it_may_write` 没有删掉（它现在由 `Operator::a_writing_implementation` 与 `writes` 一起说）。窗口的跟上读它，
而下面这些调用一格输入都不写、改的却是窗口自己读的那几格，删了它就掉判据：`switch_panel`、`save_project`、
`set_render_device`、`console`、`help_usage`、`help_about`、`close_window`、`cancel_export`、`divider`、
`window_focus`、`set_language`、`time_display`、`structure_display`、`trigger_action`、`window_key`、`structure_key`、
`time_key`、`structure_menu`。票 10 与窗口自己那几格一起删：到那时窗口读的是宿主手上的值，"可能动过会话"不再需要一格说。
