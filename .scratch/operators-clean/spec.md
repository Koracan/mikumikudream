# Spec：算子表整理与 IK 面重构

Status: ready-for-agent

## Problem Statement

控制端口用户面对的表有 119 条算子：同一种操作有两个名字，该露的被藏起来，只该验收用的露在外面；IK 这一片还把实现细节推给了用户。

具体看到的：

- 删一个镜头键要先猜哪条名字是正式的：`camera_set_key` 与 `motion_set_camera_key` 是同一笔写的两份实现；`digest` 与 `content_digest` 逐字等价。
- 单键撤销与撤销并存：`motion_restore_record` / `motion_restore_morph_record` 做的是"把历史里那一格放回来"，而 morph 的单键删除今天只能走这条恢复门——删一个 morph 键要经过"恢复历史"。
- 读不到自己刚写的东西：姿态的七格只有 internal 的 `properties` 能读；播放状态只能靠翻转一次 `play_pause`（它无参数），或者用一个会把末尾钉住的 `play`。
- 想开关一条链的 IK，做不到：整张表没有写开关的门。开关的数据在、导入在、烘焙也处置它，就是没有扳手。
- 想给一条链写目标，得先跑 `build_controllers` 造控制器轨道（写值不创建轨道），而它顺手把一段约束图文本写进了工程文件；想知道目标在哪儿，还得先"建图"。
- 折叠、接管、写值三件事各在各的门，顺序被门固定；`ik_takeover` 与 `set_controller_value` 是同一笔写的两个名字。
- `build_controllers` 生成出来的那两条控制器，接管的门直接拒："this build has no controller store yet"。

## Solution

按 `.scratch/operators-clean/table.md` 六节的决定落地：

- 一条操作一个名字。被完全覆盖的算子删除，用户改用留下的那条；单键删除补齐一条自己的门。
- 可见性按"控制端口用户是否需要它"重排：刷新与读数（`refresh_widgets`、`beat_viewport`、`properties`、`playback`、`timeline`、`discard_candidate_pose`、键表与真输入那一组）可见；成本账、验收器械、控件专用读数不可见。
- `play_pause` / `attach_view` 不再翻转：它们要目标状态，界面上用"读当前、写相反"的那一处决定。
- `edit_pose` / `edit_morph` / `edit_camera` 只举候选，落键只由 `keypose`。
- IK 面只剩三件事：看链（`ik_chains`）、写一帧的键（`ik_key`：开关 + 目标 + 极向量）、折成 FK（`ik_collapse`）。图不再是用户要管的东西：按资产算、按需算，不进编辑数据、不进工程文件、不进撤销。"开关 IK"第一次有了门。

改完的 IK 用户模型只有一句话：这个模型有几条链，每条链在某一帧驱不驱动、目标在哪。

## User Stories

1. 作为控制端口用户，我想删一个镜头键时只有一条名字可用，这样我不必先猜哪条是正式的。
2. 作为控制端口用户，我想取一个内容摘要时只有一条名字可用，这样脚本不会在两份等价实现之间漂移。
3. 作为控制端口用户，我想撤销某一键的改动时用 `undo`，而不是记住一条"恢复历史记录"的算子。
4. 作为控制端口用户，我想删一个 morph 键时有一条与骨头、镜头对称的删除门，这样删除不必经过"恢复历史"。
5. 作为控制端口用户，我想按编号选骨头或选模型时用同一个 `select_row`，这样选择只有一套模式（replace / add / remove）。
6. 作为控制端口用户，我想在写完值以后让窗口追上会话（`refresh_widgets`）并推一拍视口（`beat_viewport`），而且这两条是可见的，这样包内文档会告诉我它们的名字。
7. 作为控制端口用户，我想读回选中骨头这一帧的七格（`properties` 可见），这样我写完的姿态能被脚本核对。
8. 作为控制端口用户，我想只读地问"现在在播放吗"（`playback` 可见），这样我不必翻转一次播放状态去换这个答案。
9. 作为控制端口用户，我想只读地问时间轴的起点、帧率与最大有键帧（`timeline` 可见），这样我知道这一份动作覆盖到哪。
10. 作为控制端口用户，我想显式丢掉手势候选（`discard_candidate_pose` 可见），这样我用 preview 举起一个数以后能干净地放下。
11. 作为控制端口用户，我想让脚本按键、点像素、查键表（`window_key` / `window_pointer` / `keymap` 可见），这样"按一下 P"这种窗口行为也能无人值守地验。
12. 作为控制端口用户，我不想在可见表里看见成本账（`model_usage`、`appearance`）、验收器械（`dump_bones`）和控件专用读数（`camera_gizmo`、`viewport_picture_shot`、`time_display`、`view_mouse`、`gizmo_mouse`、`viewport_key`），这样包内文档只说用户要用的。
13. 作为控制端口用户，我想让 `switch_physics` 留在 internal，因为开关物理属于物理这一格、`set_profile` 已经能表达 "none"，这样同一格不会有两个写门。
14. 作为控制端口用户，我想让 `play_pause` 与 `attach_view` 必须说明目标状态，这样"现在是什么"与"要什么"不再由同一次调用兼任。
15. 作为窗口用户，我想按 P 或点时间轴的播放按钮仍然能开始与停止，这样改语义不会拿走我手上的东西。
16. 作为窗口用户，我想菜单里的"附着到场景相机"仍然一点就切，这样我不需要先知道它现在是不是附着。
17. 作为动作用户，我想用 `edit_pose` / `edit_morph` / `edit_camera` 只举起候选，再由一次回车（`keypose`）统一落键，这样"举"和"落"各只有一处。
18. 作为控制端口用户，我想列出这个模型的 IK 链（`ik_chains`）：名字、目标、链上诸骨、极向量、值住在哪、哪些帧带键、这一帧驱不驱动，这样我不需要知道约束图是什么。
19. 作为控制端口用户，我想在某一帧打开或关掉一条链的 IK（`ik_key(chain, frame, driven=…)`），这样"这一帧由 IK 驱动"第一次是一个我能写的格。
20. 作为控制端口用户，我想把某一帧的驱动状态设成它已经是的那样并拿到 `no_op`，这样重复执行是安全的。
21. 作为控制端口用户，我想给一条链的目标与极向量写世界坐标（`ik_key(chain, frame, goal=…, pole=…)`），这样我不必知道它落在骨键还是控制器轨道里。
22. 作为控制端口用户，我想只写开关而不动目标、或只写目标而不动开关（省略的格保留这一帧现在显示的值），这样一次调用只改我点名的东西。
23. 作为控制端口用户，我想第一次给一条合成链写值时它自己长出轨道，这样我不必先"建控制器"。
24. 作为控制端口用户，我想让一条链的目标与开关出现在行模型里，这样 `select_key` / `keypose` / `delete_key` 能像别的行一样对待它们。
25. 作为控制端口用户，我想删掉一条链某一帧的键时它回落到"这一帧没有键"（开关回落到 on，目标回落到相邻键的插值），这样删除是可预期的。
26. 作为控制端口用户，我想把一条链折成 FK（`ik_collapse`），一次撤销就能全撤回来，而且折两次与折一次逐字节相同。
27. 作为控制端口用户，我想在折链时不必自己关 IK——折进去的帧连同"关"一起落笔，这样我不会折出一份会被重新解算的键。
28. 作为控制端口用户，我想工程文件里不再有约束图这一段文本，这样我的工程只装用户写过的东西。
29. 作为控制端口用户，我想读一个仍带着旧图字段的工程时被点名拒绝，而不是被悄悄丢掉一段数据。
30. 作为控制端口用户，我想算子表的版本号随这次改动换号、包内 PYTHON-API 由表重新渲染，这样我知道承诺变了。

## Implementation Decisions

### 一、删除被完全覆盖的算子

删 `content_digest`（留 `digest`）、`motion_set_camera_key`（留 `camera_set_key`）、`motion_restore_record`、`motion_restore_morph_record`（撤销由 `undo`，单键删除由新的 morph 删除门）、`camera_gizmo`（`handles` 已含）、`viewport_picture_shot`（整窗抓图再裁）、`time_display`（`time_view` 已答同样几格）、`play`（`step_frame` 覆盖，差别只在夹末尾）、`view_mouse`、`gizmo_mouse`（`viewport_pointer` 是脚本唯一该走的指针门）、`viewport_key`（`window_key` 覆盖）、`open_session`（`new_project` 是用户门）、`switch_physics`（`set_profile` 覆盖）。

删掉 `open_session` 会带走 `camera_aspect` 唯一的写门：`new_project` 收一个可选的 `camera_aspect`（不给时保持今天的行为），这样这一格不失去门，也不新增算子。

### 二、新增 morph 的单键删除门

新增一条与 `motion_delete_key`、`motion_delete_camera_key` 同形的 morph 删除门；`delete_key` 的 morph 行改走它。删掉最后一条键就带走整条轨道的行为与骨头那道门对齐。

### 三、可见性翻正

转 visible：`beat_viewport`、`refresh_widgets`、`properties`、`playback`、`timeline`、`discard_candidate_pose`、`keymap`、`window_key`、`window_pointer`。

转 internal：`select_bone`、`select_model`、`switch_physics`、`model_usage`、`appearance`、`dump_bones`、`pixel_of`。

保持 internal：控件门与控件读数那一批（结构视图、时间视图、dock、显示开关读数、面板读数、`viewport_pointer`、`handles`、`window_focus`、`widgets` 等）。

### 四、两个开关给目标状态

`play_pause` 与 `attach_view` 的参数变为必填，语义是目标而不是翻转。界面上的三处（View 菜单的播放行、时间视图的播放按钮、View 菜单的附着行）改为"读当前状态、传相反值"：播放状态用新转 visible 的 `playback` 读，附着状态由窗口画菜单勾选时本来就在读的那一格读。菜单行仍是一次调用，不新增算子。

与表格注记的偏离：表五 #3 写的是"用内置脚本先读当前状态"。此处没有采用脚本，理由有三条——菜单脚本拿不到实参；`attached` 这一格今天没有可见读数，脚本无法自己读到它；窗口为了画菜单勾选本来就读这一格，再加一条读数就是第二个来源。实现上沿用窗口里已有的"开关类参数取反"机制（与面板、显示开关、物理那三处同形）。若不同意，这是本 spec 里唯一需要回退成脚本的地方。

### 五、`edit_*` 只举候选

`edit_pose`、`edit_morph`、`edit_camera` 去掉 `phase` 参数，只剩"把这一格举成手势候选"；落键统一由 `keypose`。窗口今天已经只给 morph 与镜头传 preview，姿态那条走的是 `properties_field`，所以界面不改路径；逐命令基线那个工具脚本要补上显式候选语义。三条里"跨模块直调实现"那一层随之消失——不再有"拒绝了却报另一个算子名"的句子。

### 六、IK 面

- 三个事实：链（派生）、开关（编辑数据里的 ik 轨）、值（编辑数据里的骨键或控制器轨道）。开关与值同属 `(chain, frame)` 一个记录、一个写门。
- `ik_chains`：读。链由 PMX 派生半加手臂链生成半合成，按资产身份缓存在派生存储，按需算。
- `ik_key`：写。`chain`、`frame` 必填；`driven`、`goal`、`pole` 至少命名一个，省略的格保留这一帧现在显示的值。`driven=true` 即"接管"，`driven=false` 即关；`goal`/`pole` 收世界坐标，由层内换算到骨键或轨道（换算点只有一处）。
- `ik_collapse`：写。读派生链；把折进去的帧连同 `driven=false` 写进同一步；幂等。
- 行模型为每条链出两行（目标、开关），`select_key` / `delete_key` / `keypose` 按行工作；IK 不再有自己的删除门。
- 图搬出编辑数据：删掉模型值里的图格与工程文件里的对应成员；读旧工程带着这个字段时点名拒绝，不静默丢弃。`build_controllers`、`build_ik_graph`、`ik_graph`、`controller_value`、`ik_takeover`、`set_controller_value` 全部消失，`collapse_controllers` 以 `ik_collapse` 的名字留下。
- 被删算子写在拒绝语里的"三步流程"文案一并改写，指向新的三个门。

### 七、表与版本

每一次改动 visible 表的 ticket 都把算子表版本号加一（同一 ticket 只加一次），包内 PYTHON-API 由 `--api-json` 重新渲染，不手改散文。

## Testing Decisions

- 接缝只有一个：Python API——在可执行文件上跑脚本，以及控制端口。新增判据只落在这里，不新开 C++ 器械。
- 一条好判据的样子：只断言外部行为。表里有这个名字吗、它可不可见、调用之后答复里的读数与 `--api-json` 的声明对得上吗、被删的名字是否以"没有这个名字"退出。不断言读数有几格、不断言散文句子。
- 每条判据都要答得出两问：它拦的是哪件真会错的事（名字对不上、可见性回退、写值落到错的家），以及产品换一种同样正确的写法时它为什么仍然绿。
- 会被判据覆盖的：删除清单（名字消失、退出码是"没有这个名字"）、可见性清单（表里的 visible 集合就是清单）、`ik_key` 的三条路（只写开关、只写目标、两个都写）、链行参与键选择与删除、`ik_collapse` 的幂等与一步撤销、旧工程带图字段被拒。
- 不写的：删除之后调用点编译不过的不需要判据；"一处来源"由类型与模块边界保证的不写判据。
- 现存判据红了就适配到新出口；主语已经不存在的直接删。本 spec 会删掉一批主语，测试净减少是正常结果。
- 单元级的东西（链的派生、世界坐标到家的换算）已经有现成判据的地方沿用，不新增。

## Out of Scope

- 手写或修正约束图的持久化（资产 sidecar，或编辑数据里的"链覆盖"）。设计里留了位置，本期不做；要做先写 ADR。
- IK 求解参数（限位、迭代数、极向量的跟随方式）的编辑面。
- PMX 里静态的 IK 开关（资产事实，不可编辑）。
- 表里已经定为"不动"的重复项：`keypose` 与 `motion_set_*`、`render_frame` 与 `set_render_device`、`digest` 与 `appearance`、`row_model` 与两条视图读数、`trigger_action` 与菜单行、单键删除门与 `delete_key`。
- 与真实 MMD 的语义核对（骨键与 IK 记录导出后的行为是否一致）不在实现范围内，但必须人工跑一次，见 Further Notes。

## Further Notes

- 删掉 `motion_restore_morph_record` 与 `set_controller_value` 之后，仍有一批拒绝语指向它们（含"fold this segment into pure FK"那句）。文案是副本，随实现一起改，不留别名。
- 用真实 MMD 验一次第六节 6.7 的第二条：`driven` 只住 ik 轨以后，把产物交给 MMD，确认"关掉 IK 的帧 + 该骨有键"与今天的观感一致。
- 本次改动会让包内 PYTHON-API 的 IK 与控制器那一节整体重写。文档由表渲染，不手写。
