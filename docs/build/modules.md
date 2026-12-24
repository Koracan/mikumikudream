# 命名模块

接口与接口分区用 .cppm，普通实现单元保留 .cpp。模块文件用 mmdm_add_modules(target visibility ...) 登记；该函数把文件放进 CMake FILE_SET CXX_MODULES，并给接口加 -fmodules-embed-all-files，使 PCM 能跨树共享。

命名模块按领域划分，一个模块只有一个主接口 .cppm，实现单元写 module <名>;。同一模块内实现单元可以共用一个 .cppm 中未导出的声明；实现单元只 import 自己用到的模块，不为每个文件复制整套 import。

已有模块：core 的 mmdm.sha256；report 的 mmdm.digest、mmdm.manifest；runtime 的 mmdm.runtime；io 的 mmdm.pmx、mmdm.vmd、mmdm.byte_sink、mmdm.text_encoding、mmdm.json；format 的 mmdm.format；physics 的 mmdm.physics_bullet（core 的 mmdm.physics 是共享物理类型与策略，Bullet 实现与配套接口都在前者）；host 的 mmdm.host。

保留在头文件边界的自研与第三方接口：

- io/data_sink.h、io/data_sink_declaring.h、io/declared_shape.h：operator_base.cppm、operators.cppm、session.cppm 的 global module fragment 直接包含它们；GMF 不能 import 模块。
- io/nanoem_support.h：包住 nanoem C 头，并带 NOMINMAX / WIN32_LEAN_AND_MEAN 宏。
- host/control_port.h、host/control_port_internal.h：winsock2 / POSIX socket 头与平台宏；这些头若进入模块接口的 GMF，会与消费者的 winsock2/windows 头重复声明。
- host/python_*.h、host/data_sink_python.h：Python.h 的 C API 与宏边界。
- Qt moc 头与 src/gui 的 Qt 消费单位、src/mcp 的独立静态 CRT 目标保持原样；它们只复用所需模块接口。

Windows 与 Linux 使用同一套 Clang、CMake 与 Ninja 模块流程；接口和实现单元都进入共享编译缓存。
