# 进度：73 条算子搬了多少

测量方式（可复算）：对产品侧 `mmdm.exe --api-json` 的每个名字，看它在 `src/operators_next` 里是否有同名串。

| | 数 |
| --- | --- |
| 产品侧（今天） | 73 |
| 已在新层注册 | **72** |
| 还剩 | **1**（`status`，票 10b 删掉 → 产品 72 条） |

## 里程碑（2026-11-13）

**除 `status` 之外，产品里每一条算子都在新层上有了一条实现。** `status` 不是要搬的东西：它的内容（这一跑的面貌）现在是 `state` 的读数，前端改读它自己收到的上一条答案。

## 器械

十八台探针，`instrument done steps=442 failures=0`。主文件 139 行（票 17 拆完：每族一份文件，主文件只剩注册与总账）。

## 现在（2026-11-13 之夜）

**产品已经切到新三层。** main `da8dab65`：旧 `src/gui`/`src/cli` 已删，`mmdm.exe` 来自 `src/cli`、
`mmdm_gui.exe` 来自 `src/gui`（两棵新树），`--api-json` 72 / 111、同一个 schema `mmdm.api.next/2`、
器械 `steps=483 failures=0`、fast 134、full 196、`mise run pack` 绿（77 项 / 29,470,563 字节）。

## 接下来

| 票 | 内容 |
| --- | --- |
| 10c3 | 界面层能力补齐（文件对话框、键位表、右键菜单、可点性、贴图/控件 JSON）（在飞） |
| 11a | 最后 20 个旧头搬出新层（新层对旧层零 include） |
| 11b | 纯删除 `src/session`、`src/operators`、`src/render` 与 `AppSessionHost`/`HostSessionLender`/`AppSession`/`app_picture`/`FileDialogAnswers` |