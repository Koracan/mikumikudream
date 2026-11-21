# 08: 收口：删三个服务算子与两套对话框

**What to build:** 算子表里不再有 ask_path、ask_choice、time_start；文件对话框的 kind 表、QML 的三个对话框实例与它们背后的 C++ 类全部消失；七条菜单命令仍按 04–07 的行为工作。

**Blocked by:** 04, 05, 06, 07

**Status:** done

- [x] ask_path、ask_choice、time_start 从算子表与 --api-json 消失；MMDM_API_VERSION 加一。
- [x] 文件对话框 kind/glob/caption 表、QML 的三个对话框实例、背后的 C++ 对话框类与登记全部删除。
- [x] 七条菜单命令仍按 04–07 的行为工作。
- [x] 脚本不再调用已删算子；用过它们的判据已改造或删除。
- [x] 构建、lint、便携包构建绿；不再有指向已删对话框的 QML backend 调用。

## 落地

- `e3890043`（−637 行）：`ask_path`、`ask_choice`、`time_start` 三个算子与它们的数据写法、`src/gui/file_dialogs.*` 的 kind/glob/caption 表、`Main.qml` 里三个对话框实例、`ChoiceDialog` / `NumberDialog` 两个类与它们的 `Q_PROPERTY`、`path_asked_for` / `number_asked_for` / `note_a_dialog_opened` / `a_dialog_is_up_` 全部删除；`modal_is_up()` 只剩 `QApplication::activeModalWidget() != nullptr`。
- `--api-json`：`mmdm.api/23` 105 条 → `mmdm.api/24` 102 条，三个名字不在其中；`python_module.entries` 补上 `invoke_operator`、`scope`、`command`（后两个是 Stage 2 票 01 落地后欠的账），`tools/api_doc_prose.md` 同时补两节散文，`test_100`/`test_34` 绿。
- catalog 删掉 `time_view.start_question`（它唯一的读者是 `time_start`）；`dialog.number_accept/dismiss` 留着（`mmdm_dialogs` 读），打开/保存的 caption 与 filters 留着（七条脚本读）。
- 七条菜单行仍按 04–07 的行为工作：`test_106/107/108/109` 未改而绿；`src/`、`tests/`、`tools/`、`docs/` 里再没有任何一处写着这三个名字。
- 模态探针重跑：只剩 Qt 模态栈作为证人时，端口仍在框开着时排队、关掉才答（1184 ms），键位表在框开着时不收键。
