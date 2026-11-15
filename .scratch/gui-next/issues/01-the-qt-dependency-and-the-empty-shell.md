# 01: Qt Quick 进钉住的工具链，影子树空壳与逐文件对照表

**What to build:** 新 GUI 的第一张票只做「能建、能开、能核对」这三件事。Qt Quick 从这一张票起就是钉住的工具链的一部分：取回的 archives 加入 qtdeclarative，安装校验的 stamp 与打包白名单、钉白名单的两条判据、以及 `mise run pack` 的验收同时跟上（包会变大，接受）。开发构建同时产出产品那份 GUI 与新的 `mmdm_gui_next.exe`，便携构建只产出产品那一份。新 exe 起来是一个空白窗口（有标题、会退出），`--api-json` 答得出 JSON。最后交一张逐文件的对照表：每一个 GUI 源文件一行，「旧文件 → 新文件、旧符号 → 新符号」，它是这一轮「1:1」的可核对形式。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 取回配方与安装校验都带上 qtdeclarative，校验红则 `mise run fetch_qt` 红
- [ ] 打包白名单与钉它的两条判据跟着改，`mise run pack` 仍绿（包变大是接受的）
- [ ] 开发构建产出两份 GUI，便携构建只产出产品那份，包里仍只有一份 GUI
- [ ] 新 exe 能在真窗口与 offscreen 两种平台下起来并退出，`--api-json` 答 JSON
- [ ] 对照表入库：GUI 的每个源文件一行，符号逐个对应，没有「待定」
