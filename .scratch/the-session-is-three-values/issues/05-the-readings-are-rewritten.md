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
| 05b | 伸手到宿主的那一族 | `save_project`、`export_progress`、`cancel_export`、`export_baked_vmd`、`export_camera`、`generate_fixtures`、`set_render_device` |

05a1 先做，因为它把"答案的形状 + 派生存储的第一格 + 宿主面形参"三件事一次立起来，后面五张照它写。

删除旧段时的连带纪律：旧段被删之后，它的消费者（GUI 的状态行、CLI 的答案拼装、旧算子的声明）必须在同一张票里一起剪掉，构建要绿。产品在这一轮中途是**变小的**，那是这一轮的代价，不是缺陷。
