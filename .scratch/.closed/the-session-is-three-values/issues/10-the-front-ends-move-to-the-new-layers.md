# 10: 前端与命令行改指新层

**What to build:** 两个前端一起搬到新层：界面层那 39 条算子（mmdm_gui.exe 的接口表有而 mmdm.exe 没有的那些）的实现体参数换成三份值加本次调用的参数；界面层里的行为依赖改走新接缝（读经一个函数、跑行经两个函数、写经宿主）；命令行的三个文件改指新层。

名字、声明、实现与注册清单仍全部住在界面层——这些算子是界面层添加的，算子层只提供注册的接口（一族一个钩子、算子形与口），不知道界面层加了什么。

这张票期间两个前端可以编不过。关闭条件是接口表里那 39 条逐条仍在，不是"编过了"。

**Blocked by:** 09

**Status:** split into 10a / 10b / 10b1 / 10b2 / 10b3 / 10b4 / 10c（2026-11-13：一张票放不下三个概念，且它们各自的判据不同）

拆成这些顺序票：

- `10a-the-values-move-into-the-new-session-layer.md`：值搬进新会话层，临时边消失，两个 exe 字节不变
- `10b-the-interface-layer-moves.md`：**只交了 `status` 删掉**（产品 73 → 72）；其余两项在动手时发现它们的前置是"界面层整层搬家"，于是再拆成 10b1–10b4（理由逐条写在 `10b-report.md`）
- `10b1-the-viewport-assembly-moves.md`：视口装配与它那一槽派生存储进新层（批字节逐字相同）
- `10b2-the-landing-takes-the-delta.md`：落地点连 `EditDelta` 一起进新层（史那一侧的账逐字相同）
- `10b3-the-host-face-moves-and-the-interface-layer-holds-it.md`：宿主面进 `src/host_next/`，界面层指过去（三条读数逐字相同，39 条不动）
- `10b4-the-interface-layer-operators-take-the-three-values.md`：宿主那格会话换成 `session::Session`，39 条换签名、注册进新算子层
- `10c-the-command-line-and-the-control-port.md`：命令行与控制端口搬过去、无窗口画布落进视图那一格、三条承诺在新层上跑绿

本票剩下的部分是这几张的**验收总纲**（下面的勾选清单仍然有效，由 10c 收尾时逐条对）。

为什么 10b 要再拆：39 条换签名要求界面层自己持有一份 `session::Session`，而那件事的前置是"装配、落地点的 delta、宿主面"三样先各有新家——它们原本不在任何票里，且与"第二套宿主 / 写面说谎"两条禁令直接冲突。

- [ ] 39 条的名字、参数与写面在 mmdm_gui.exe 的接口表里逐条不变（重新构建后比对，贴结果；摘要文本允许改）
- [ ] 界面层与命令行里搜不到会话对象、借条、旧宿主的方法（读数）
- [ ] 界面层里 include 会话层头文件的文件，只剩清单里点名的那些且只为类型（贴清单）
- [ ] 两个前端都能从新层启动并真的跑起来（不是编过，是跑起来）
- [ ] 三条承诺判据仍从算子调用口进、仍跑
- [ ] 没有为迁移留下任何兼容口（别名、转发、兼容 accessor、临时打包结构、旧签名并存）

## Comments

为什么 39 条是判据：它是机器可读接口里"界面层添加的东西"的全部，定义是"mmdm_gui.exe 的接口表有而 mmdm.exe 没有"，可数、可比、不靠判断。实测 39 条：30 条不写会话、6 条写视图、3 条写编辑数据与视图。

为什么允许中途编不过：为过渡造第二套宿主、第二份注册、给类型加 next 名字，都是几天后必死的中间形态；而没有它们，"缺什么"由编译器逐条说清，比两套都绿更诚实。

注册不需要两套：注册模块今天就是按链接哪个二进制取不同的清单符号——界面那一族由界面层提供，命令行给空表。

内部推进顺序（都在这一张票里）：五个算子实现文件 → 界面层的三个清单函数 → 28 个文件的行为依赖 → 命令行三个文件。

## 技负责补充的清单项（2026-11-13）

- [ ] 值的类型与它们的写门搬进新会话层：`view.*`、`view_write.*`、`undo.*`、`session_state.*`、`selection.*`（约 2.4k 行）。理由：39 条里有 6 条写视图、3 条写编辑数据与视图，实现要就地造新值。
- [ ] 搬完之后，票 04 记下的那条临时边 `mmdm_session_next → mmdm_session` 消失。
- [ ] 界面层算子表的钩子 `interface_layer_operators()` 的声明搬进新算子层；命令行仍是空表。
- [ ] 39 条一律按不纯处理（可收可不收 `State &`，不作检查）；窗口访问仍走界面层自己的 `the_window_of_this_call()`。
- [ ] `answer_shape` 这一格允许变（用户裁决）：只有名字、参数与写面锁死。
- [ ] 控制端口（`src/control`，宿主面）跟着宿主搬进新宿主层；三条承诺判据（`test_427`/`test_428`/`test_431`）在这一张票结束时已经在新层上跑绿。
- [ ] `status` 这条算子删掉之后，界面层的状态行改读它自己收到的上一条答案（`interface_reading_operators.cpp` 今天按名字调它）。

- [ ] `profiles` 在哪必须在票 10 之前说清：`the_resolved_profile` 的 `profile_origin` 随 exe 所在目录变（`build/` 下是 `exe-relative-profiles`，换目录跑变 `builtin-default`）。切过去之后同一份文档在两台机器上会解析出两份物理档——那正是"同一份内容同一份字节"要防的事。
- [ ] 新层的注册钩子要有产品注册点（今天 `register_the_state_family()` 只有器械自己调）。
- [ ] `state` 那张格子表搬进新层时，把旧表的 `load_end` 一格（`src/session/session_state.cpp` 的 `session_state_cells()` 里那一行、`SessionStateCells::load_end`、`AppState::load_end_frame`）与 `src/operators_next/reading_text.cpp` 的 `without_the_load_end_cell` 帮手**一起删**：07a 把那一格从答案里删了，帮手是把旧序列化器打出的那一格剪掉的边界删除，两者同生同死。

- [ ] `render_frame` 是最后一条没搬的产品算子，它要**渲染设备**——设备归前端，所以这一条在搬前端时落地：算子拿设备（界面层给的那一份）、画一帧、把画面交给答案的 `outputs`。搬完这一条，产品 72 条里 71 条在新层上（`status` 已删）。
