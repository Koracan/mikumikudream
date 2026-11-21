# 08: 收口：删三个服务算子与两套对话框

**What to build:** 算子表里不再有 ask_path、ask_choice、time_start；文件对话框的 kind 表、QML 的三个对话框实例与它们背后的 C++ 类全部消失；七条菜单命令仍按 04–07 的行为工作。

**Blocked by:** 04, 05, 06, 07

**Status:** ready-for-agent

- [ ] ask_path、ask_choice、time_start 从算子表与 --api-json 消失；MMDM_API_VERSION 加一。
- [ ] 文件对话框 kind/glob/caption 表、QML 的三个对话框实例、背后的 C++ 对话框类与登记全部删除。
- [ ] 七条菜单命令仍按 04–07 的行为工作。
- [ ] 脚本不再调用已删算子；用过它们的判据已改造或删除。
- [ ] 构建、lint、便携包构建绿；不再有指向已删对话框的 QML backend 调用。
