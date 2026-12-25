# Windows 工具链

Windows 和 Linux 都由 mise 安装官方 LLVM，使用 clang 和 clang++ 的 GNU 风格命令行。clang-format 和 clang-scan-deps 来自同一份发行包。版本见 `mise.toml`。

Windows 保持 MSVC ABI，使用 MSVC STL、Windows SDK 和 LLVM 链接器。无需开发人员命令提示符。构建入口通过 vswhere 和注册表解析工具集与 SDK；可用 `MMDM_MSVC_ROOT`、`MMDM_WINSDK_ROOT` 覆盖。

- 构建入口按文件本身识别 mise shim，在 mise 环境中向 `mise which` 求真程序，显式覆盖原样保留，无 mise 环境按 PATH。
- 编译器以解析后的绝对路径交给 CMake，子进程 PATH 先放解析出的工具目录，shim 排在前面时也不会再被选中。
- `VCToolsInstallDir` 和 `LIB` 指向选定工具集及库目录。CMake 缓存中的 `MMDM_MSVC_ROOT` 用于打包时定位 CRT 和 dumpbin。
- Qt、CPython 和主程序使用动态 CRT。独立的 MCP 程序静态链接 CRT。
- 可执行文件嵌入 UTF-8 活动代码页清单。便携包额外嵌入私有程序集依赖。
- 产品目标用 `-ffp-contract=off` 禁止浮点乘加收缩。
