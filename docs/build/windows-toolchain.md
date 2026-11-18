# Windows 上的工具链：五个值每次 configure 当场解析

构建入口不认识「这台机器上 VS 装在哪」。编译器、cmake、ninja 都从 `PATH` 上来（mise 的 `[tools]`），
MSVC 与 SDK 的那四个工具路径每次 configure 之前由 `vswhere` 与一条注册表查询当场解析。
本仓不缓存它们；CMake 会把它们记进编译器探测产物，那一份见「configure 什么时候跑」。
没有开发人员命令提示符这一步：不需要任何环境捕获，也不存在任何「读回来的环境」。

## 编译器与 cmake/ninja 从 mise 来

`mise.toml` 的 `[tools]` 是这三个工具唯一的版本声明：

| 工具 | 声明 | 出处 |
|---|---|---|
| `clang-cl` | `clang = "23.1.4"` | mise 的 clang 包（`Library/bin/clang-cl.exe` 与它的 shim） |
| `cmake` | `cmake = "4.3.1"` | mise |
| `ninja` | `ninja = "1.13.2"` | mise |

依赖通道的注入吃的是 CMake 4.3 的两个未文档化变量，所以 CMake 的版本是构建正确性的一部分，不能随手升。
依赖行由编译器自己的 `/showIncludes` 给出，注入挂在顶层 `project()` 的末尾。

换成 `/showIncludes` 的只有 MSVC 前端：`cl` 与 `clang-cl`。GCC 家族保持 CMake 自己的 `-MD` / `-MF`。
判据是 `CMAKE_<LANG>_COMPILER_ID` 与 `CMAKE_<LANG>_COMPILER_FRONTEND_VARIANT` 两处，
不是 `CMAKE_<LANG>_DEPFILE_FORMAT`：clang-cl 的那个变量是空的，按它判断会把 clang-cl 也放回 depfile 通道，
而那条通道给 clang-cl 的 `-clang:-MD` 拼法 ccache 判成 `unsupported_compiler_option`，整条编译就不进缓存。

构建入口比较 `PATH` 上 `clang-cl` 自报的 maj.min 与 `[tools]` 里声明的那个；不一致只打一行 `[WARN]`，
退出码不变 —— 一次 mise 升级不该把一次改动判红。别的平台上没有这段比较，也没有 MSVC / SDK 那套解析：
编译器钉成 `gcc` / `g++` 这一对，由 `tools/cmake_driver.py` 显式交给 configure。

## C++20

标准只在 `CMakeLists.txt` 一处（`CMAKE_CXX_STANDARD 20`），clang-cl 收 `-std:c++20`。`--version` 报的那个
`(C++20)` 由 `src/runtime/version_text.cpp` 的 `static_assert` 钉住：标准改了而它没跟上，就编不过。

C++17 下 clang-cl 默认带 `-fdelayed-template-parsing`（`-###` 里看得见）：模板体留到实例化才解析，写错的名字
因此晚报、甚至不报。C++20 下它不再默认开启，模板体在定义处就解析。于是头文件里不能拿 Qt 的三个空宏
`slots` / `signals` / `emit` 做标识符 —— 声明会被抹掉，报的是一句离原因很远的 `expected unqualified-id`。

路径文本只有一条路：`src/core/path_text.h` 的 `from_utf8` / `to_utf8`（`u8path` 自 C++20 起 deprecated，
`.string()` 给的是 ANSI 代码页，中文路径会在盘上找不到）。依赖通道与标准无关：`-std:` 只是 `FLAGS` 里的
一个字，`deps = msvc` 与 `/showIncludes` 一字未动。

## 浮点：FMA 收缩关掉

clang 默认把 `a * b + c` 合成一条 FMA，MSVC 的 `/fp:precise` 不会。同一份源码因此可能算出不同的浮点
字节，而本仓的契约是「同一份源码产出逐字节相同的资产」—— `assets/fixtures` 里那些被记账的字节就是这条
契约的样本。所以每个产品 target 都带 `-Xclang -ffp-contract=off`（见 `cmake/mmdm_common.cmake`）。
拼法必须是 `-Xclang`：`-clang:` 前缀会让 ccache 把整条命令行判成 `unsupported_compiler_option`、
静默不缓存。

## 五个值：vswhere 与一条注册表查询

每次 configure 之前解析这五个值，逐个断言在盘上：

| 值 | 从哪来 |
|---|---|
| MSVC 工具目录 | `<VS>\VC\Tools\MSVC\<最高版本>`；`<VS>` 由 `vswhere` 答 |
| `link.exe` | 上面那份 `bin\Hostx64\x64\link.exe` |
| `lib.exe` | 同一目录下的 `lib.exe` |
| `rc.exe` | `<SDK>\bin\<版本>\x64\rc.exe` |
| `mt.exe` | 同一目录下的 `mt.exe` |

`<VS>` 来自 `C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe`：

```
vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
```

`<SDK>` 来自注册表（Python 的 `winreg`，不起 `reg.exe`）：`HKLM\SOFTWARE\Microsoft\Windows Kits\Installed Roots`
的 `KitsRoot10`；第二来源是 `HKLM\SOFTWARE\WOW6432Node\Microsoft SDKs\Windows\v10.0` 的 `InstallationFolder`。
SDK 版本取最高的那一个，但**三样都在**才算：`bin\<版本>\x64` 下的 `rc.exe` 与 `mt.exe`，以及
`Include\<版本>`。只按数字取最高不够：本机 `bin` 里还有 10.0.14393.0 这类只剩工具的旧目录。

两条覆盖：`MMDM_MSVC_ROOT` 与 `MMDM_WINSDK_ROOT` 指另一份 VS / SDK（判据也用它们造出「某一个值不在盘上」
的现场）。解析顺序是：显式覆盖，其次是 `vswhere` / 注册表。缺任何一个值都在 configure 之前以点名的失败
退出（退出码 1），判词点名是哪一个值、找过哪条路径、以及用哪个变量覆盖 —— 而不是等到链接期看见一句
「打不开文件」。

## 子进程环境

子进程只多两个变量，不是一份从别处捕获来的环境：

- `VCToolsInstallDir` —— clang-cl 自己从它派生 MSVC 的头文件与库目录；
- `LIB` —— 三个库目录（`<MSVC>\lib\x64`、`<SDK>\Lib\<版本>\ucrt\x64`、`<SDK>\Lib\<版本>\um\x64`），
  交给那条直接起 `link.exe` 的链接规则：它不经编译器，自己派生不了库路径。

configure 参数里另有 `-DCMAKE_C_COMPILER=clang-cl`、`-DCMAKE_CXX_COMPILER=clang-cl`、
`-DCMAKE_LINKER`、`-DCMAKE_AR`、`-DCMAKE_RC_COMPILER`、`-DCMAKE_MT`。

## configure 什么时候跑

只有两条同时成立时才会 configure：

1. build 目录里已经有 `CMakeCache.txt` 与 `build.ninja`；
2. 这一次要传的每个 `-D` 都等于 CMake 此刻会用的那个值（路径按 `/\`、大小写抹平后比较）。

「CMake 此刻会用的值」不总是缓存里的那个：编译器探测把 `CMAKE_LINKER` / `CMAKE_AR` / `CMAKE_RC_COMPILER`
/ `CMAKE_MT` 写进 `CMakeFiles/<版本>/CMake*Compiler.cmake`，那些 `set()` 是普通变量，压过缓存里的同名 `-D`，
链接规则就照它们生成。所以换一份 VS（或原地升级工具集）时，只把 `-D` 改对不够：那几个文件在，
`lib.exe` 与 `link.exe` 的旧路径就一直留在链接规则里。判据比的是这两处里探测产物优先，
对不上就先把这些 `.cmake` 删掉，让这一次 configure 重新探测；`.obj` 与 `.ninja` 一个不碰。

`CMakeLists.txt` 或某个 `.cmake` 变了不用这里管：`cmake --build` 自己会重跑 configure
（`build.ninja` 里就有那条规则），重跑时用的正是缓存里这些值。任一 `-D` 对不上就一定重新 configure ——
那一跑里 GUI 开关守卫照样先跑。

## 读数

编译缓存的读数只在这一次真的跑过 ninja 边时才问 ccache（见 `docs/build/compiler-cache.md`）。

## 机器级缓存

`%LOCALAPPDATA%\mikumikudream\` 下这几份都是「删了只是下一次慢一点」：

| 文件 | 是什么 | 删掉的代价 |
|---|---|---|
| `ccache/` | 编译缓存本体 | 下一棵树重新全量编 |
| `ccache-version.json` | 启动器版本（经 mise shim 问一次要 1.2 s） | 下一次构建 +1.2 s |
| `ccache-stats.json` | 上一次 ccache 读数的快照 | 下一次有编译的构建少一行命中率读数 |

工具链不在里面：那五个值每次 configure 重新解析，升级 VS 或 SDK 之后不需要删任何缓存。
落点可以用 `MMDM_MACHINE_CACHE` 挪走（判据用它把缓存关进自己的临时目录）。
