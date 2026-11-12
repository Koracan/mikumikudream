# 05: 读数在新树上重写

**What to build:** 读数那一族在影子树上按新会话重写：签名是本次调用的参数、三份 const 值、宿主递进来的派生存储；答案不带载荷。造答案那一段搬进新树，“这一版没有界面层”那句拒绝文本也搬进新树。写面类型在这里第一次按那时的参数表写出来。

写完删掉旧树上读数那一段。

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] 读数算子的签名里没有会话类型（全仓搜新树）
- [ ] 写面由返回类型算出来，且第一次被用上
- [ ] 旧树上读数那一段已删（贴删掉的文件与行数）
- [ ] 临时目标仍编得过
- [ ] 没有为迁移留下任何兼容口

## Comments

读数先做：它不落地、不改值，答案不带载荷，写面那套形状先以最简的一格被验证。它也顺手把资产缓存与求值那一侧从旧会话上剪下来——后面三族都要用。

若这一族超出一次上下文，按概念再切（例如“资产与摘要”“行模型”“导出进度”各一张），不按层切。

## 拆票（技负责定，2026-11-12）

读数这一族是 28 条算子（实测：`--api-json` 里写面为空的 28 条），一次上下文装不下。按概念切成六张，各票的完成条件都是同一句话：这一段在新树上重写完毕，**旧树上那一段已删**，临时目标仍编得过。

| 票 | 概念 | 算子 |
| --- | --- | --- |
| 05a1 | 状态那一族 | `state`、`status`、`phases`、`appearance`、`evidence` |
| 05a2 | 骨架读数 | `properties`、`handles`、`controller_value`、`ik_graph`、`model_usage`、`dump_bones` |
| 05a3 | 摘要 | `digest`、`content_digest`、`timeline` |
| 05a4 | 行模型 | `row_model` |
| 05a5 | 账 | `world_diagnostics`、`derived_store`、`derived_store_budget`、`reset_physics`、`switch_panel` |
| 05b | 伸手到 `State` 的那一族 | `save_project`、`export_progress`、`cancel_export`、`export_baked_vmd`、`export_camera`、`generate_fixtures`、`set_render_device` |

05a1 先做，因为它把"答案的形状 + 派生存储的第一格 + 宿主面形参"三件事一次立起来，后面五张照它写。

删除旧段时的连带纪律：旧段被删之后，它的消费者（GUI 的状态行、CLI 的答案拼装、旧算子的声明）必须在同一张票里一起剪掉，构建要绿。产品在这一轮中途是**变小的**，那是这一轮的代价，不是缺陷。

## 拆票（技负责定，2026-11-13，按"纯与不纯"的新裁决重切）

读数这一族是 28 条算子（实测），一次上下文装不下。先做一张**形状票**，后面每一张都照它写。

| 票 | 概念 | 算子 |
| --- | --- | --- |
| 05a2 | 形状：派生存储进算子层、纯/不纯两副签名、`State`；把 05a1 那五条迁过去 | `state` 去掉四格、改成不纯并报 `State` 的三格、`status` 删 |
| 05a0 | 手势现场并进 `View`（含旧树连锁），`gizmo_mouse` 成纯函数 | 无新算子 |
| 05a3 | 骨架读数（等 05a0） | `properties`、`handles`、`controller_value`、`ik_graph`、`model_usage`、`dump_bones` |
| 05a4 | 摘要 | `digest`、`content_digest`、`timeline` |
| 05a5 | 行模型 | `row_model` |
| 05a6 | 账 | `world_diagnostics`、`derived_store`、`derived_store_budget`、`reset_physics` |
| 05b | 伸手到 `State` 的那一族 | `save_project`、`export_progress`、`cancel_export`、`export_baked_vmd`、`export_camera`、`generate_fixtures`、`set_render_device` |

`status` 整条删掉（`mmdm.exe` 73 → 72 条）：那一句 status 与 message 由那一步的答案自己带。`state` 改成不纯，顺带报 `State` 的内容，不新开算子。纯不纯**不进 `--api-json`**（用户：暂不暴露）。`appearance` 剥掉画面格，剩下的留在算子层（按钮：剥格不搬条）。

## 进度

| 票 | 状态 | 读数 |
| --- | --- | --- |
| 05a1 状态那一族 | 已并（`d54c648d`） | 五条读数在新树注册；旧树零改动；fast 134 绿 |
| 05a2 形状 | 已并（`c1d288ae`） | 派生存储进算子层、两副签名、`State` |
| 05b 伸手到 `State` 的那一族 | 已并 | 七条在新树注册、导出表填成真的；旧树零改动；产品仍 73 条、两个 exe 字节不变；fast 134 绿 |


### 05a3 开工前必须知道的两条（来自 05a0 的交接）

1. **手势已经在 `View` 里**（`view.gesture()`，类型 `GizmoGesture`）。老树里 `the_properties`/`the_handles` 会写手势的 `evaluated_frame` 与 `site`；**新树的读数不许落地**，所以这两格该跟着求值器与"交接的像素对"走，不要写进视图。`picture_key` 读整格手势是对的（手抄一份"画面读了哪几格"会成为第二个来源），正因如此读数写手势会让画面键无谓地变。
2. **候选姿态那一格改名成 `candidate`**（原 `gesture_`，类型 `GestureOverride`），写门是 `write_the_candidate`；"手势"这个名字现在专指 `GizmoGesture`。

### 一处归类改正（实测）

`switch_panel` 今天在旧树里**声明写面为空**，但它的实现调 `session.switch_panel` 就地改了视图的面板格——声明的写面在撒谎。新树里它是"写视图"那一条，归票 06，不留在账那一族。

同一类病在旧树里还有两处：`properties` 与 `handles` 会写手势的 `evaluated_frame`/`site`（那是宿主格，所以旧树看不出来）。新树里读数不落地，这两格跟着求值器与交接的像素对走。

## 执行顺序（技负责改，2026-11-13）

票号是写规格时的顺序，实测下来的依赖不一样：好几条"视图写"与"编辑写"要先有**时间线机器**（求值、世界、拾取），而机器在票 09。所以按依赖重排：

| 步 | 票 | 为什么在这个位置 |
| --- | --- | --- |
| 1 | 05a5、05a6、05b | 收尾读数 |
| 2 | 08 史三写者 | 纯值级（推检查点、撤销重做都是 `EditStack` 与 `EditData` 的值变换），不依赖机器 |
| 3 | 09a 时间线机器 | `set_frame`/`step_frame`/`pick`/`render_display`/`dump_bones` 都要它 |
| 4 | 06 视图写 | 上面那一半要机器，机器到位后一次写完 |
| 5 | 07 编辑写 | `collapse_controllers`/`ik_takeover`/`build_ik_graph` 要折叠复演与 IK，机器已到位 |
| 6 | 09b 手柄机器 | 拖拽要视图写先立住 |
| 7 | 10、11 | 前端搬家、删旧层 |

09 原来那张票允许按机器切两张，就按这条走：09a 时间线机器、09b 手柄机器。
