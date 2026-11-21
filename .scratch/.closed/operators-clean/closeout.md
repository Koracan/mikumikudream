# 算子表整理与 IK 面重构 —— 收尾

13 张票全部落地。表从 119 条收缩到 105 条，可见的从 64 条减到 61 条，IK 面只剩三条门：`ik_chains`、`ik_key`、`ik_collapse`。

## 这一批落地了什么

- **一条操作一个名字**：18 个"同一件事的第二个名字"退场（`content_digest`、`motion_set_camera_key`、`motion_restore_record`、`motion_restore_morph_record`、`open_session`、`camera_gizmo`、`viewport_picture_shot`、`time_display`、`play`、`view_mouse`、`gizmo_mouse`、`build_ik_graph`、`build_controllers`、`ik_graph`、`ik_takeover`、`controller_value`、`set_controller_value`、`collapse_controllers`），新增 4 个（`ik_chains`、`ik_key`、`ik_collapse`、`motion_delete_morph_key`）。morph 第一次有了与骨头、镜头对称的单键删除门。
- **可见性按"控制端口用户是否需要它"翻正**：九条转 visible（刷新、视口推一拍、七格读数、播放读数、时间轴、丢候选、键表与两条真输入），六条转 internal（按编号选骨头/模型、物理开关、成本账、装配字节、骨骼转储）。
- **两个开关说目标**：`play_pause` 与 `attach_view` 的参数必填、语义是"要到的状态"；界面三处（View 菜单播放行、时间视图播放按钮、ctrl+P）走窗口已有的"读一格、传相反"机制，仍是一次调用。
- **举候选与落键分家**：`edit_pose` / `edit_morph` / `edit_camera` 只剩"举候选"，落键只有 `keypose`；跨模块直调那一层与"拒绝了却报另一个算子名"的句子一并消失。
- **IK 只剩三个事实**：链（资产算出来的）、开关（动作的 IK 轨，没记录就是开）、值（骨键或控制器轨道）。`driven` 不再由"有没有控制器的键"回答，折链不再需要"先写关、下一帧再恢复"那一对让步与恢复。
- **图搬出编辑数据**：模型值里没有图那一格，工程文件没有那个成员，求值与折链读同一份派生计划；一份仍带着 `ik_graph` 的旧工程被点名拒绝，不静默丢弃。

## 决定落在哪一份文档

- [ADR-0008](../../docs/adr/0008-controllers-the-graph-and-takeover.md) 正文不动，末尾补记一条：链是资产算出来的，开关只住 IK 轨，写这一侧只有三个门。
- 词条（`docs/glossary/scene-editing.md`）：新增 **IK 链**；**约束图** 退场；**模型值** 的成员少一个；**控制器** 不再自称"IK 这一侧唯一的主语"；**写门** 的清单里没有图。
- 号：`mmdm.api/8` → `/21`，一张改过可见表的票一涨。

## 这一批的提交流

```
110ac122 merge: 票 08 ik_chains 落地，算子表 mmdm.api/9
c273573c merge: 票 01 删掉八个被覆盖的算子名字，算子表 mmdm.api/10
53b4f7a8 merge: 票 02 morph 有了自己的单键删除门，算子表 mmdm.api/11
51ef1388 merge: 票 09 ik_key 写一条链一帧的开关，算子表 mmdm.api/12
d6684a84 merge: 票 03 两条恢复历史记录的算子退场，算子表 mmdm.api/13
406832e5 merge: 票 11 ik_key 写目标与极向量，算子表 mmdm.api/14
6673d1b0 merge: 票 05 三条 edit 算子只举候选，算子表 mmdm.api/15
b9d2e63e merge: 票 04 空文档只剩 new_project 一道门，算子表 mmdm.api/16
45cf2405 merge: 票 10 ik_collapse 读派生链、折进去的帧写一步，算子表 mmdm.api/17
11f0be15 merge: 票 06 两个开关说目标，算子表 mmdm.api/18
05287735 merge: 票 07 可见性一次翻正，算子表 mmdm.api/19
4608912e merge: 票 12 链的目标与开关是行，算子表 mmdm.api/20
62bcec34 merge: 票 13 约束图搬出编辑数据，算子表 mmdm.api/21
```

合并之间还有四条主干上的修补：两条判据适配（`dfcb7487`、`ca68a951`）、工程文件那条过期注释（`dc7ad227`）、`i18n/catalog.tsv` 里三条指向已退场算子的文案（`623d2b62`）。

## 读数对照

| | 基线 | 这一批 |
|---|---|---|
| 读数文件 | `20261121T071156Z-fast-j4.txt` | `20261121T105156Z-fast-j7.txt` |
| 提交 | `3a9e1abb` | `623d2b62` |
| 用例 | 168：passed 168 | 240：passed 240 |
| 核数 | 4 | 7 |

`readings compare` 的结论：`counts: a[passed=168 …] -> b[passed=240 …]`，两边 failed / errored / skipped / unknown 都是 0；`0 case(s) only in a`，72 条只在 b（13 张票新写的判据模块），没有模块或用例在改名之外消失。契约之外只报了 PERF 三格（`blocks 24 -> 37`、`floor 12.3 -> 8.6`、`work 49.4 -> 60.5`），按纪律只提示、不判定。

全量档一趟（`--tier full -j 10`）：`cases=302 passed=302 failed=0`。自检档一趟（`--tier self-test -j 10`）：`cases=387 passed=387 failed=0`。

## 逐条核 spec 的"不做什么"

| spec 里的说法 | 现状 |
|---|---|
| 手写或修正约束图的持久化（资产 sidecar / 编辑数据里的链覆盖） | 没有：`src/` 里 `sidecar` 与 `chain_override` 各 0 处 |
| IK 求解参数（限位、迭代数、极向量的跟随方式）的编辑面 | 没有：表里名字含 `limit` / `iter` 的算子 0 条 |
| PMX 里静态的 IK 开关（资产事实，不可编辑） | 没有写面：`ik_key` 写的是动作的 IK 轨，资产里的开关只被读 |
| 表里已定为"不动"的重复项 | 都在：`keypose` 与 `motion_set_key` / `motion_set_morph_key`、`render_frame` 与 `set_render_device`、`digest` 与 `appearance`、`row_model` 与两条视图读数、`trigger_action`、三道单键删除门与 `delete_key`。唯一少的是 `motion_set_camera_key`，那是"删"那一节点名删的（它是镜头键的第二份实现，不是 keypose 与单行写的关系） |
| 与真实 MMD 的语义核对（Further Notes 要求人工跑一次） | 没跑：harness 与安装都在（`C:/Users/korac/Blender/MikuMikuDance`，`d3d9.dll` 与 `mmdbridge_scripts/` 在位），但它要拿桌面独占锁、真点真敲跑一次导出 AVI，与当时正在用这台机器的人抢桌面 |

## 未了的事

- **真实 MMD 那一次核对**：配方在 `tools/mmd_harness/README.md`，要验的是第六节 6.7 第二条——`driven` 只住 ik 轨以后，"关掉 IK 的帧 + 该骨有键"交给 MMD 之后与今天的观感是否一致。留给人跑。
- **旧工程一律读不进来**：旧构建给每个模型项无条件写了 `ik_graph`（哪怕为空），所以每一份旧工程都会撞同一条点名拒绝。这是"不静默丢弃"的代价，拒绝语给出唯一出路（删掉那个成员再开）。不留迁移路径是这一批的口径。
- **时间视图内置手势脚本触发内嵌 CPython 中止**：脚本在时间视图坐标上连续触发内置手势脚本时，报 `PyImport_AppendInittab() may not be called after Py_Initialize()` 并中止；单独发 press/release 复现不出来，这条路不经本批改动的代码。既有缺陷，本批没动。
- **骨头门删末键留下空轨道**：`motion_delete_key` 删掉最后一条键之后值里留一条空轨道，morph 门则带走（`morph_key_taken_away`）。原本提供"`bone_track_dropped_if_empty`"的只有恢复历史那条门，它随票 03 一起退场，于是这个不对称只剩在骨头门上。要统一得单开一条把丢轨接进骨头门，会改那一道门的值与撤销身份。
- **`docs/adr/summary.md` 里 0008 那一行**仍只写旧决定（"转换只建约束，动过的帧才改由 IK 驱动"）。它是索引、不是 0008 的正文，按用户口径没有动。

## 收尾之后：用户报的一处回归（票 14）

13 张票落地之后用户报"视口的 g/r 快捷键都不能用了"，接着报"中键也不能连续动"。两处都在把 view_mouse / gizmo_mouse 并进 viewport_pointer 的那一段里：pointer_arrived 只在"这一下带了按钮"时送 held，而键盘拖拽的每一移动都不带按钮，于是"按着"这句话从来没送出去；viewport_pointer 的闸也只认左键与右键，不认"不带按钮、按键还按着"的移动；hoverMoveEvent 还把"没有按键"写成 none，被按钮校验当场拒掉；pointer_held 每一下被写回"没按着"则是中键那一路的第四处。四处都已改。基线 eba0ae8e 与这一批跑同一个驱动（.dsh/lead/ab_drive.py）：基线两件事都通，这一批修之前两件都断，修之后两件都通。判据是 tests/test_102_a_drag_follows_the_pointer.py，它必须走手那一条路（window_pointer）；第一版走了门（viewport_pointer），于是在真窗口断着、在判据里绿着。

同一处还看见两件事，各自立了票没有动：15（escape 放掉拖拽之后画面没有回到键上）、16（`window_key` 的 `landed` 在同一个算子连着落两次时报空）。

这一批的快档判据当时全绿：它没有一条判据真的按一次 g 再动一次鼠标。

