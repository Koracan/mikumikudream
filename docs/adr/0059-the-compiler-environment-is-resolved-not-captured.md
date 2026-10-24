# 59. 编译器环境每次 configure 当场解析，不缓存

**状态：** 已接受（2026-10-25）。它**修订** [ADR-0050](0050-the-compiler-environment-is-read-once-and-configure-is-skipped.md)：
那一份的「vcvars 只跑一次、把环境读回来按身份缓存」这一半被本文件取代；另一半「configure 只在该跑
时跑」不受影响，仍然成立。

## 决定

构建不再捕捉编译器环境。工具链的五个值由 `vswhere` 与一条注册表查询当场解析，不落缓存：

- MSVC 工具目录：`vswhere -latest … -property installationPath` 之下的 `VC\Tools\MSVC\<最高版本>`；
- `link.exe` 与 `lib.exe`：同一目录的 `bin\Hostx64\x64\`；
- `rc.exe` 与 `mt.exe`：Windows Kits 注册表根下最高 SDK 版本的 `bin\<版本>\x64\`。

五个值逐个在 configure 之前断言存在；缺一个就以点名的失败退出（退出码 1），判词说清是哪一个值、
找过哪条路径、用哪个变量覆盖。模拟的只是「这台机器上 VS 与 SDK 装在哪」，不是一份要作废的副本。

子进程只多两个变量：`VCToolsInstallDir`（clang-cl 自己从它派生 MSVC 的头文件与库目录）与 `LIB`
（三个库目录：MSVC 的 `lib\x64`、SDK 的 `ucrt\x64` 与 `um\x64`）。之外一个变量都不改。

## 四个 -D 为什么必要

configure 参数里有 `-DCMAKE_C_COMPILER=clang-cl`、`-DCMAKE_CXX_COMPILER=clang-cl`，以及四个工具
值：`CMAKE_LINKER`、`CMAKE_AR`、`CMAKE_RC_COMPILER`、`CMAKE_MT`。四个值都必须显式交过去，
因为 CMake 的 clang-cl 链接规则直接起 MSVC 的 `link.exe`，不经编译器：编译器自己派生不了库路径，
也找不到那个链接器。缺了它们，头文件能编过，链接期才看见一句「打不开文件」。

## 代价

这台机器上仍然需要 VS 与 Windows SDK：`link.exe`、`rc.exe`、`mt.exe`、`dumpbin.exe` 与
CRT redist 仍由它们提供。换掉的只是「每次构建要一次 vcvars 与它那份快照」。

解析属于构建入口，不属于构建描述：`cmake/` 不该知道这台机器上 VS 装在哪。
