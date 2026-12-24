# 命名模块

接口与接口分区用 .cppm，普通实现单元保留 .cpp。模块文件统一经 mmdm_add_modules(target visibility ...) 登记；该函数把文件放进 CMake FILE_SET CXX_MODULES，并给接口加 -fmodules-embed-all-files，使 PCM 能跨树共享。

命名模块按领域划分，一个模块只有一个主接口 .cppm，实现单元写 module <名>;。模块声明之前只放该单元需要的标准头、自研头与平台头，模块声明之后才 import 其它模块。实现单元按实际使用保留头部与 import，不把全套头复制到每个文件；同一模块内实现单元可以共用主接口里未导出的声明。

保留在头文件边界的自研与第三方接口：

- io/nanoem_support.h：包住 nanoem C 头，并带 NOMINMAX / WIN32_LEAN_AND_MEAN 宏。
- host/control_port.h、host/control_port_internal.h：winsock2 / POSIX socket 头与平台宏；这些头若进入模块接口的 GMF，会与消费者的 winsock2/windows 头重复声明。
- host/python_*.h、host/data_sink_python.h：Python.h 的 C API 与宏边界。
- Qt moc 头与 src/gui 的 Qt 消费单位、src/mcp 的独立静态 CRT 目标保持原样；它们只复用所需模块接口。

Windows 与 Linux 使用同一套 Clang、CMake 与 Ninja 模块流程；接口和实现单元都进入共享编译缓存。

编辑器使用 clangd 时需启用 `--experimental-modules-support`：`.clangd` 移除 `-fmodules-embed-all-files`，clangd 在 `build/.cache/clangd/modules` 自建不嵌入的本地 PCM，避免与产品 PCM 的内嵌头冲突；产品构建与共享缓存不变。首次需约 100 秒构建模块，之后复用本地 PCM。
