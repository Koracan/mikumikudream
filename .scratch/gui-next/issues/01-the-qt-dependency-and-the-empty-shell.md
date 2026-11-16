# 01: Qt Quick 进钉住的工具链，影子树空壳与七步脚本骨架

**What to build:** 新 GUI 的第一张票只做「能建、能开、能核对」。qtdeclarative 进钉住的工具链（取回配方、安装校验 stamp、打包白名单、钉白名单的判据、`mise run pack` 验收一起改），开发构建同时产出产品那份 GUI 与 `mmdm_gui_next.exe`，便携构建只产出产品那份。新 exe 起来是一个空的 `ApplicationWindow`（有标题、菜单栏与状态行占位）。测试入口加一个与 `--mmdm` 同形的参数，用来点名窗口那份 GUI。最后立起「七步交互脚本」的骨架：控制端口驱动、开窗、关窗、报退出码——这一张票只要求它跑通首尾两步。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 取回配方与安装校验都带上 qtdeclarative，校验红则 `mise run fetch_qt` 红
- [ ] 打包白名单与钉它的判据跟着改，`mise run pack` 仍绿（包变大是接受的），包里仍只有一份 GUI
- [ ] 开发构建产出两份 GUI，便携构建只产出产品那份
- [ ] 新 exe 在真窗口与 offscreen 下都能起来、能退出，退出码 0，`--api-json` 答 JSON
- [ ] 测试入口能点名用哪份 GUI（缺省仍是产品那份），窗口冷启动预算不因此翻倍
- [ ] 七步交互脚本骨架能跑通「开窗 → 关窗 → 退出码 0」并把读数写进票面
- [ ] 票面含「有意为之 / 框架机械工作」清单（本票覆盖移植外壳与构建那一段）

