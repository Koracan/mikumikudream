# 命名模块

接口与接口分区用 .cppm，普通实现单元保留 .cpp。模块文件统一经 mmdm_add_modules(target visibility ...) 登记；该函数把文件放进 CMake FILE_SET CXX_MODULES，并用 `-Xclang=-fmodules-embed-file=...` 嵌入接口自身与 EXTRA_EMBED 列出的项目文件，使 PCM 能跨树共享。系统头不嵌入，GUI 的预编译头才能与 PCM 共存；`mmdm_physics` 的 Bullet 头走 EMBED_ALL。

命名模块按领域划分，一个模块只有一个主接口 .cppm，实现单元写 module <名>;。模块声明之前只放该单元需要的标准头、自研头与平台头，模块声明之后才 import 其它模块。实现单元按实际使用保留头部与 import，不把全套头复制到每个文件；同一模块内实现单元可以共用主接口里未导出的声明。接口的全局模块片段引入的项目头要列入该 target 的 EXTRA_EMBED。

保留在头文件边界的自研与第三方接口：

- io/nanoem_support.h：包住 nanoem C 头，并带 NOMINMAX / WIN32_LEAN_AND_MEAN 宏。
- host/control_port.h、host/control_port_internal.h：winsock2 / POSIX socket 头与平台宏；这些头若进入模块接口的 GMF，会与消费者的 winsock2/windows 头重复声明。
- host/python_*.h、host/data_sink_python.h：Python.h 的 C API 与宏边界。
- Qt moc 头与 src/gui 的 Qt 消费单位、src/mcp 的独立静态 CRT 目标保持原样；它们只复用所需模块接口。

Windows 与 Linux 使用同一套 Clang、CMake 与 Ninja 模块流程；接口和实现单元都进入共享编译缓存。

build.py 在构建前对成批缺失的 .ddi 做一次批处理扫描；依赖尚未生成的预编译头的单元留给 Ninja 在其就绪后扫描。Ninja 的扫描规则带真实编译参数，命中预扫描结果就直接落盘，否则用同一组参数直接调用 clang-scan-deps，增量与头依赖失效都由 Ninja 判定。写入 .ddi 的 requires 按完全相等的对象稳定去重。

编辑器使用 clangd 时必须启用 `--experimental-modules-support`：`.clangd` 移除 `-fmodule-file=*`、`-fmodules-embed-all-files` 与 `-Xclang=-fmodules-embed-file=*`，clangd 在 `build/.cache/clangd/modules` 自建不嵌入的本地 PCM，避免复用嵌入头的产品 PCM；产品构建与共享缓存不变。
