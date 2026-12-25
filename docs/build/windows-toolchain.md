# Windows 工具链

Windows 和 Linux 都由 mise 安装官方 LLVM，使用 clang 和 clang++ 的 GNU 风格命令行。clang-format 和 clang-scan-deps 来自同一份发行包。版本见 `mise.toml`。

Windows 保持 MSVC ABI，使用 MSVC STL、Windows SDK 和 LLVM 链接器。无需开发人员命令提示符。构建入口通过 vswhere 和注册表解析工具集与 SDK；可用 `MMDM_MSVC_ROOT`、`MMDM_WINSDK_ROOT` 覆盖。

- 构建入口从任务的 `PATH` 取工具路径。`MMDM_CMAKE`、`MMDM_NINJA`、`MMDM_CLANG`、`MMDM_CLANGXX`、`MMDM_SCCACHE` 可分别指定其他可执行文件。
- 编译器以绝对路径交给 CMake；CMake 从编译器所在目录解析同包的链接器与归档工具，不依赖 PATH。资源编译器同时写进 `CMAKE_RC_COMPILER` 和 `CMAKE_RC_COMPILER_INIT`，否则 CMake 会从 PATH 找到 `llvm-rc` 并启用资源预处理规则。
- `VCToolsInstallDir` 和 `LIB` 指向选定工具集及库目录。CMake 缓存中的 `MMDM_MSVC_ROOT` 用于打包时定位 CRT 和 dumpbin。
- Qt、CPython 和主程序使用动态 CRT。独立的 MCP 程序静态链接 CRT。
- 可执行文件嵌入 UTF-8 活动代码页清单。便携包额外嵌入私有程序集依赖。
- 产品目标用 `-ffp-contract=off` 禁止浮点乘加收缩。
