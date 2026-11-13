# 10b4: 39 条换签名，注册进新算子层

**What to build:** 宿主那一格会话换成 `session::Session`；39 条界面算子（`mmdm_gui.exe` 的接口表有而 `mmdm.exe` 没有的那些）的实现体参数换成「三份值 + 本次调用的参数」（可收 `State &`，一律按不纯处理、不作检查），经新那扇口 `operators::OperatorDoor::call(name, params, session::Session &, out)` 跑。名字、声明、实现与注册清单仍全部住在界面层；算子层只提供注册的接口（一族一个钩子、算子形与口）。钩子 `interface_layer_operators()` 的声明搬进 `src/operators_next/`，命令行仍是空表。写面等于返回类型，而写面锁死：三条写 `{document, view}` 的（`gizmo_mouse`、`properties_field`、`viewport_key`）返回 `AnswerWith<EditData, View>`，六条写视图的（`beat_viewport`、`play`、`structure_row`、`time_cell`、`time_frame`、`view_mouse`）返回 `AnswerWith<View>`，其余 30 条返回 `Answer`（`answer_shape` 允许变，用户裁决）。窗口访问仍走界面层自己的 `the_window_of_this_call()`；界面层里的行为依赖只走三条接缝（读经一个函数 `the_reading_answer`、跑行经两个函数 `run_the_operator_call`/`fold_the_answer`、写经宿主 `host.call`）。三条写 `{document,view}` 的落地靠 10b2 的那一笔账，批字节靠 10b1 的那一份装配。

**Blocked by:** 10b3

**Status:** ready-for-agent

- [ ] **39/39 名字、参数、写面不变**：`mmdm_gui.exe --api-json` 里那 39 条逐条与基线相同（贴条数与比对方法：按名字取对象，`name`/`params`/`writes` 逐格比）
- [ ] `mmdm.exe --api-json` 仍 **72 条**；命令行那一侧 `interface_layer_operators()` 仍是空表（贴读数）
- [ ] 39 条一律不纯（可收可不收 `State &`，不作检查）；窗口访问仍走 `the_window_of_this_call()`（读数：那一处的调用点清单）
- [ ] 钩子 `interface_layer_operators()` 的声明住 `src/operators_next/`（读数：`src/operators/interface_layer_operators.h` 不存在），GUI 与命令行各给一份定义
- [ ] 界面层里 include 会话层头文件的文件只剩清单里点名的那些且只为类型（贴清单：文件名 + 为什么只要类型；读数：`grep -rn 'session/' src/gui`）
- [ ] 界面层里零借条、零旧宿主方法：`the_session_of`、`the_session_this_call_reads`、`WritingContext`、`ReadingContext`、`LandTheEdit` 在 `src/gui` 里零命中（贴读数）
- [ ] 写面等于返回类型：三条 `{document,view}` 与六条 `{view}` 的 `static_assert(writes_of_the_implementation<…> == …)` 各一处；`answer_shape` 变了的地方逐条列出（允许）
- [ ] 那条临时边 `mmdm_host_next → mmdm_session` 不在（贴 `ninja -t commands` 的链接输入与 `mmdm_host_next` 的库清单）
- [ ] `mmdm_gui.exe` 真跑：`--self-test`、`--smoke-test`、一条 `python --script`（贴读数；`status` 仍不在表里，状态行仍读它自己收到的上一条答案）
- [ ] 器械 `instrument done steps=442 failures=0` 逐字不变；fast 134 绿；full 196 绿（先 `mise run portable-build`）
- [ ] 没有为迁移留兼容口（别名、转发、兼容 accessor、临时打包结构、旧签名并存）

## Comments

39 条为什么留在旧层直到这一票（2026-11-13 裁决）：`beat_viewport`、`camera_gizmo`、`pixel_of`、`gizmo_mouse`、`view_mouse`、`viewport_key`、`properties_field`、`play`、`close_window`、`console`、`help_usage`、`help_about` 这 12 条今天要的东西（装配、落地点那笔账、判词/状态、手柄现场、面板写回、控制台与退出流程）在 10b1/10b2/10b3 之前没有新家；先给它们换签名等于把三份值当装饰、把写面留成谎。

这一票之后界面层与旧层的接触面只剩类型（读数在清单里），于是 10c 能把命令行与控制端口也指过去，11 才能是纯删除。
