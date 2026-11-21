# 02: PySide6 钉住并随便携包发出

**What to build:** 一份与宿主 Qt 同版本、abi3 的 PySide6 随产品走：开发机构建出的 mmdm_gui 与解压到任意目录的便携包都能 import PySide6，并和宿主共用同一套 Qt；版本不匹配在 configure 或打包期就红。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 校验器把 PySide6-Essentials 与 shiboken6 的版本钉到 Qt 的 pin（今天 6.11.2），ABI 为 abi3；不匹配时 configure 或打包期失败并点名。
- [ ] 开发机上由 mise 任务取钉死的 wheel 并装进嵌入 CPython 前缀；不依赖机器上碰巧装过的包。
- [ ] 便携包带上绑定与 shiboken；Python 运行时的 ._pth 能 import 它们；自带 Qt 副本剪掉或保留有一个明确结论（剪掉的那版先验证，跑不通退回整份）。
- [ ] 开发版与便携包里的 mmdm_gui 都能 import PySide6，qVersion 是 6.11.2，QLibraryInfo 指向宿主或包内 Qt。
- [ ] 第三方清单、许可正文与便携包 manifest 含 PySide6 与 shiboken。
