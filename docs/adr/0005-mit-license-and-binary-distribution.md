# 以 MIT 发布，并在 GitHub Release 分发二进制

MikuMikuDream 以 MIT 许可发布，并在 GitHub Release 上分发二进制包。选宽松许可是为了让 PMX/VMD 读写器与物理烘焙器能被其他工具复用——本项目的价值不在独占实现，而在把 MMD 兼容的可复现烘焙做出来。**因为这个项目要分发二进制，Qt 6 必须动态链接**：LGPLv3 要求终端用户能够替换 Qt 库，静态链接即违反该条件。Bullet（zlib）与 saba（MIT）只要求在第三方声明中保留出处。

## Consequences

- **任何静态链接 Qt 的做法都是发布阻断项**，包括把 Qt 打成单一可执行文件的分发方式。
- 发行包必须附 `THIRD_PARTY_NOTICES`，至少覆盖 saba（MIT）、MikuMikuFormats（CC0）、Bullet（zlib）、Qt（LGPLv3），以及 saba 内 vendored 的 glm / spdlog / sol2+lua / imgui / stb / tinyxfileloader 等。
- 只允许引入 LGPLv3 兼容的 Qt 模块；GPL-only 的附加模块不得进入依赖。
- 依赖必须可复现地钉死（aqtinstall 的 Qt 版本、Bullet 2.89 的 sha256、MSVC 工具集），否则"分发的二进制"与"仓库里的源码"会对不上。
- 模型与动作资产（含任何测试用模型）一律不进仓库、不进发行包。
