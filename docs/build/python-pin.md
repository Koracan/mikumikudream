# 嵌入的 CPython

- 只比系列（major.minor）。唯一来源是 `tools/runtime/verify_python_pin.py` 的 `PIN_SERIES`；同系列里换 patch 放行，报告里照原样打出实际版本（那是事实）。
- 期望 ABI 两个构建都来自 pin。便携 exe 只认 exe 旁的 `python/`，不回退；开发版在构建前缀缺失或不是实际加载的 `python3XX.dll` 所在安装时，用加载库对应的安装。显式 `MMDM_PYTHON_HOME` 仍优先于构建前缀与自动回退。
- 换解释器：`MMDM_PYTHON_ROOT=<另一个前缀>`。给了不算数：构建与测试都先拿它校验系列，不符就红、不 configure；要放行只能改 `PIN_SERIES`。
- 三条链路都先校验再动手：`mise run build`（configure 之前）、`mise run test`（build 之前）、configure 阶段本身（`cmake/mmdm_python.cmake`，非 0 就 `FATAL_ERROR`，消息里带找到的完整版本、期望的系列与校验器的输出）。
- 随附的那一份：官方 embeddable `python-3.14.6-embed-amd64.zip`，身份是它自己的 sha256（`tools/runtime/python_embed.py` 的 `SHIPPED_VERSION` / `PUBLISHED_SHA256`），取回 `mise run fetch_python_embed`。
- `MMDM_PYTHON_ROOT` 在 `mise.toml` 的 `[env]` 里声明一次，没显式给时取 mise 解析出来的工具 python（`[tools] python`），仓库里不写死任何一台机器的路径。
