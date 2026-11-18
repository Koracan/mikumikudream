# Windows 工具链

构建入口不认识「这台机器上 VS 装在哪」：编译器、cmake、ninja 从 `PATH`（mise 的 `[tools]`）上来，MSVC 与 SDK 的五个值每次 configure 之前由 `vswhere` 与一条注册表查询当场解析。不需要开发人员命令提示符，也没有任何要读回来的环境。

## 0. 三个工具

`mise.toml` 的 `[tools]` 是 `clang-cl` / `cmake` / `ninja` 唯一的版本声明。CMake 的版本是构建正确性的一部分（依赖通道吃 4.3 的两个未文档化变量），不随手升。构建入口比较 `PATH` 上 `clang-cl` 自报的 maj.min 与声明值，不一致只打一行 `[WARN]`，退出码不变。

## 1. 五个值

| 值 | 从哪来 |
|---|---|
| MSVC 工具目录 | `<VS>\VC\Tools\MSVC\<最高版本>` |
| `link.exe` / `lib.exe` | 上面那份 `bin\Hostx64\x64\` |
| `rc.exe` / `mt.exe` | `<SDK>\bin\<版本>\x64\` |

`<VS>` 由 `vswhere` 答；`<SDK>` 由注册表（Python 的 `winreg`，不起 `reg.exe`）。SDK 版本取最高，并且 `rc.exe`、`mt.exe`、`Include\<版本>` 三样都在才算 —— 数字最高的那个可能只剩工具。覆盖：`MMDM_MSVC_ROOT` / `MMDM_WINSDK_ROOT`。缺任何一个值都在 configure 之前点名失败（rc 1）：是哪一个值、找过哪条路径、用哪个变量覆盖，而不是等到链接期看见「打不开文件」。

## 2. 子进程环境

只多两个变量：`VCToolsInstallDir`（clang-cl 从它派生 MSVC 的头文件与库目录）与 `LIB`（三个库目录，交给直接起 `link.exe` 的那条链接规则）。另加 `-DCMAKE_C_COMPILER` / `CXX_COMPILER` / `LINKER` / `AR` / `RC_COMPILER` / `MT`。

## 3. configure 什么时候跑

只有两条同时成立：build 目录里已有 `CMakeCache.txt` 与 `build.ninja`，且这次要传的每个 `-D` 都等于 CMake 此刻会用的值（路径按 `\` / `/`、大小写抹平后比）。

「此刻会用」不总是缓存里的那个：编译器探测把 `CMAKE_LINKER` / `AR` / `RC_COMPILER` / `MT` 写进 `CMakeFiles/<版本>/CMake*Compiler.cmake`，那些 `set()` 是普通变量，压过缓存里的同名 `-D`。所以换一份 VS、或原地升级工具集时，改对 `-D` 不够：删掉那几个 `.cmake` 让这次 configure 重新探测，`.obj` 与 `.ninja` 一个不碰。`CMakeLists.txt` 或某个 `.cmake` 变了不用这里管：`cmake --build` 自己会重跑 configure。

## 4. C++20

标准只在 `CMakeLists.txt` 一处；`--version` 报的 `(C++20)` 由 `src/runtime/version_text.cpp` 的 `static_assert` 钉住。C++20 下 clang-cl 不再默认 `-fdelayed-template-parsing`，模板体在定义处就解析：头文件里拿 Qt 的 `slots` / `signals` / `emit` 三个空宏做标识符，声明被抹掉，报的是一句离原因很远的 `expected unqualified-id`。

路径文本只有一条路：`src/core/path_text.h` 的 `from_utf8` / `to_utf8`。`u8path` 自 C++20 起 deprecated，`.string()` 给的是 ANSI 代码页，中文路径在盘上找不到。

## 5. 浮点：FMA 收缩关掉

clang 默认把 `a * b + c` 合成一条 FMA，MSVC 的 `/fp:precise` 不会，同一份源码因此可能算出不同的浮点字节；契约是「同一份源码产出逐字节相同的资产」，`assets/fixtures` 里被记账的字节就是这条契约的样本。每个产品 target 都带 `-Xclang -ffp-contract=off`（见 `cmake/mmdm_common.cmake`）。拼法必须走 `-Xclang`：`-clang:` 前缀会让 ccache 把整条命令行判成 `unsupported_compiler_option`、静默不缓存。

## 6. 机器级缓存

`%LOCALAPPDATA%\mikumikudream\` 下这几份删了只是下一次慢一点：`ccache/`（缓存本体）、`ccache-version.json`（启动器版本，问一次要 1.2 s）、`ccache-stats.json`（上一次 ccache 读数的快照，删了少一行命中率）。工具链不在里面：五个值每次 configure 重新解析，升级 VS 或 SDK 之后不需要删任何缓存。落点可用 `MMDM_MACHINE_CACHE` 挪走。
