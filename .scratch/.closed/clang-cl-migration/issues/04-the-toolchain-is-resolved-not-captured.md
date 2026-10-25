# 04 工具链当场解析，构建不再捕捉编译器环境

**要建的**：`mise run build` 在一个没有 `vcvars` 的环境里能从头构建出 `build/mmdm.exe`：
编译器是 `PATH` 上的 `clang-cl`，MSVC 与 SDK 的五个值由 `vswhere` 与一条注册表查询当场解析
（不缓存），缺任何一个都在 configure 之前点名失败。机器级快照目录、缓存形状版本号、
构建入口的 `vcvars` 旋钮一起消失。编译器与 CMake/ninja 的版本声明进 `[tools]`，
编译器 maj.min 与声明不符只打一行 `[WARN]`。产品侧只有一处身份字符串从"MSVC"改成如实自称。
自检档里测"只读一次 vcvars"的那一格删掉。

**Blocked by:** 01, 02, 03

**Status:** done（分支 clang-04-toolchain；基于 cf624804；读数见 Comments）

- [x] `MMDM_VCVARS` 指向不存在的路径时，`mise run build` 仍然成功（这个旋钮已经不存在，设了也不生效）。
- [x] 首次构建之后机器级缓存目录里不再出现环境快照那一份。
- [x] 五个值里缺一个（例如把工具目录指向不存在的路径）时，configure 之前以点名的方式失败。
- [x] 编译器版本自报为 clang，且产品里查版本的那条路径报出的不是 "MSVC"。
- [x] `mise run test --tier fast` 绿；`--tier self-test` 绿（`toolchain-environment` 那一格已删）。
- [x] 便携构建（`MMDM_PORTABLE_BUILD=ON`）在同一份改动下仍然构建通过。

## Comments

**落地**（七个代码提交 + 本文件）

- `7644f21c` 工具链解析：`tools/cmake_driver.py` 删掉 vcvars 捕获整条线（`_capture` /
  `_read_or_capture` / `_stamp` / `_cache_file` / `ENV_CACHE_VERSION` / `REQUIRED_ENV` 与
  `machine_cache` 的用法），换成「PATH → 显式覆盖 → DEFAULTS」的 cmake/ninja 解析、「显式覆盖 >
  vswhere」的 MSVC 工具目录、「显式覆盖 > 注册表（`KitsRoot10`，WOW6432Node 下
  `InstallationFolder` 作第二来源）」的 SDK。SDK 版本取最高的、但**三样都在**的那一个
  （`bin\<ver>\x64` 的 rc.exe 与 mt.exe，以及 `Include\<ver>` —— 本机 bin 里有 10.0.14393.0
  这类只剩工具的旧目录）。五个值逐个断言，缺一个抛 `ToolchainMissing(label, path, hint)`；子进程
  环境只加 `VCToolsInstallDir` 与 `LIB`（三个库目录）。`-D` 的路径用 `/` 拼：CMake 把
  `CMAKE_RC_COMPILER` 写进自己生成的 `.cmake` 的 `set()` 时不转义，反斜杠是一条语法错误。
  `mise-tasks/build.py`：编译器探针改成 PATH 上的 clang-cl（版本 maj.min 与 `[tools]` 比，不一致
  只打一行 `[WARN]`）、configure 参数加六个 `-D`、configure-skip 按「这个名字此刻指向哪个文件」比
  编译器那两个 `-D`（CMake 会把程序名换成绝对路径再写进缓存）。`mise.toml`：`[tools]` 加
  clang/cmake/ninja，`MMDM_VCVARS` 换成 `MMDM_MSVC_ROOT` 与 `MMDM_WINSDK_ROOT` 两个覆盖旋钮。
- `627b240f` 依赖通道的边界：顶层 `project()` 把 C 一起声明出来。`CMAKE_PROJECT_INCLUDE` 只在
  **顶层** `project()` 末尾被包含，而 C 是在 nanoem 自己的 `project(... LANGUAGES C CXX)` 里第一次
  enable 的 —— 那门语言在子目录作用域拿到平台模块写下的 depfile 通道，没有钩子回来改它。改之前
  CXX 是 msvc、C 是 `deps = gcc` + `-clang:-MD`，那 8 个 C TU 静默不进缓存。
- `585fbcc4` 浮点：产品 target 加 `-Xclang -ffp-contract=off`（只给 clang 系）。MSVC 的
  `/fp:precise` 不把 `a*b+c` 合成一条 FMA，clang 默认会 —— 见下面第三格判据。
- `44164680` 产品身份：`version_operator.cpp` 先认 `__clang__`（clang-cl 也定义 `_MSC_VER`，
  顺序不能倒），报 `clang-cl <maj>.<min>.<patch> (C++17)`。
- `edbb9f72` 两格判据读 clang 的拼法（`-imsvc`、`-clang:-ferror-limit=0`）；`65d83d33` 判据的
  假仓库助手跟着造假的 MSVC/SDK，删掉 vcvars 那一格、新增「五个值缺一个」；`72a17f6a` 文档。
- 本文件：读数。ADR 与词汇表是票 05 的事，这里不写。

**读数**（本机 14 逻辑核；shell 里 `INCLUDE` / `LIB` / `VCINSTALLDIR` / `VCToolsInstallDir`
全空，`where cl` 找不到 —— 没有 vcvars；构建全部 `CMAKE_BUILD_PARALLEL_LEVEL=14`）

1. **干净重来。** `rm -rf build` 之后 `mise run build`：rc=0，66 s（configure 31.0 s 是其中一段），
   `[OK] D:\...\build\mmdm.exe`，`compiler cache: 465 requests: 464 hit / 1 miss (99.8%)`（缓存是
   前几次构建留下的，不是空缓存）。紧接着再跑：rc=0，5 s，`ninja: no work to do.` 与
   `[INFO] configure skipped: ...`。
2. **`MMDM_VCVARS` 已经不存在。** `MMDM_VCVARS=D:/no-such-vcvars64.bat mise run build`：rc=0，
   `ninja: no work to do.` + `[OK]`。这个名字在代码、`mise.toml`、判据与文档里都不剩。
3. **机器级缓存里不再有 `toolchain-env`。** 清掉旧实现留下的
   `%LOCALAPPDATA%\mikumikudream\toolchain-env\vcvars-99677e1964768de4.json`（mtime 2026-10-24
   13:44，来自主检出上一次构建）之后，第一次构建结束时目录里只有 `ccache/`、
   `ccache-version.json`（02:44）、`ccache-stats.json`（02:54）；`toolchain-env` 连目录都没有再出现。
4. **五个值缺一个。** 三份现场，日志都只有三行（任务头、`[FAIL]`、任务失败），没有一条 cmake：
   - `MMDM_MSVC_ROOT=D:/no-such-msvc-root` → rc=1，
     `[FAIL] MSVC tool directory was not found: "D:/no-such-msvc-root\VC\Tools\MSVC" (no version directory under it (MMDM_MSVC_ROOT=D:/no-such-msvc-root); set MMDM_MSVC_ROOT to the Visual Studio installation)`
   - `MMDM_WINSDK_ROOT=D:/no-such-sdk-root` → rc=1，
     `[FAIL] Windows SDK version was not found: "D:/no-such-sdk-root" (no version under it holds rc.exe, mt.exe and Include\<version> at once (MMDM_WINSDK_ROOT=D:/no-such-sdk-root); set MMDM_WINSDK_ROOT)`
   - 一份只有 `link.exe`、没有 `lib.exe` 的假 MSVC 根 → rc=1，
     `[FAIL] MSVC lib.exe was not found: "...\bin\Hostx64\x64\lib.exe" (...)`（点名的是那一个值，
     不是"整份 VS 不在"）。
5. **编译器自报。** `clang-cl --version` → `clang version 23.1.4` / `Target: x86_64-pc-windows-msvc`
   / `InstalledDir: ...\mise\installs\clang\23.1.4\Library\bin`；`mise.toml` 声明
   `clang = "23.1.4"`，正常构建没有 `[WARN]`。把声明临时改成 `23.2`（mise 会拒绝安装一个不存在的
   版本，所以用 `MISE_DISABLE_TOOLS=clang` + PATH 上一个自报 23.1.4 的包装跑入口）：
   `[WARN] ...\clang-cl.CMD reports clang 23.1.4 but mise.toml [tools] declares clang = '23.2'; this run goes on`，
   rc=0，然后把声明改回。产品里：`build/mmdm.exe version` → `clang-cl 23.1.4 (C++17)`（不是 "MSVC"）。
6. **依赖通道。** `build/CMakeFiles/rules.ninja`：30 条编译规则，`deps = msvc` 30、命令行含
   `/showIncludes` 30、`depfile = ` 0、`-clang:-M*` 0；`build/build.ninja` 里 `-clang:-M*` 0。
   `ninja -C build -t deps`：100 449 条依赖行，含 `Koracan` 0、指向别的工树 0、`Program Files` 0。
   那 8 个 nanoem C TU（`C_COMPILER__nanoem` 曾经是 `deps = gcc` + `-clang:-MD`）：删掉它们的
   `.obj` 重编，`compiler cache: 8 requests: 8 hit / 0 miss (100.0%)`，`ccache --print-stats` 的
   `unsupported_compiler_option` 0。跨树：另起一棵 `...\.dsh\wt\t04-cctest`（同一 HEAD + 同一份
   补丁、同一个 `CCACHE_DIR`）整份构建 `465 requests: 464 hit / 1 miss (99.8%)`，再删一个 C TU 重编
   `1 requests: 1 hit / 0 miss`。mise 的 cmake 4.3.1 与 VS 自带的 4.3.1-msvc1 都认这个落点：修 C
   之前两者都给出同样的 29 msvc + 1 gcc（configure-only 复现），修之后都是 30/30。
7. **测试。** `mise run test --tier fast -j 14`：1540 / 1540 绿（136 s；改判据之前是 1537/1540，见下一节）。
   `mise run test --tier self-test -j 14`：319 / 319 绿（83 s）。`toolchain-environment` 那一格删了，
   同一模块新增了「五个值缺一个」那一格，所以自检档总数不变。提交之后（`dirty=no`、
   `branch=clang-04-toolchain`、`exe-sha256=0469f1c3…`）两支又各跑了一遍：快档 1540/1540 绿
   （124.5 s），自检档 319/319 绿（72.2 s）。
8. **便携。** `mise run portable-build`：rc=0，240 s，`[OK] ...\build\portable-build\mmdm.exe`；
   再跑一次 7 s，`ninja: no work to do.` + configure skipped。便携构建的规则里同样有
   `-Xclang -ffp-contract=off`。
9. **二进制。** `build/mmdm.exe version`：rc=0，`MikuMikuDream 0.1.0 (tool version)` /
   `Bullet 2.76 (BT_BULLET_VERSION=276)` / `clang-cl 23.1.4 (C++17)` / `[OK] version`；
   `MMDM_DATA_DIR=D:/tmp/t04-datadir build/mmdm.exe --data-dir`：rc=0，
   `[OK] data dirs are usable: D:/tmp/t04-datadir`。

**三格判据：编译器换源暴露出来的假绿与拼法**（都经批准）

- `test_133_the_first_windowless_host`（端口核心看不见 Qt）：`-imsvc` 是 clang-cl 给 system include
  的拼法，判据只认 `-I` 与 `-external:I`，于是 gui 那些 TU 在这条判据眼里一条 Qt 都没有（现测 41 条
  TU、316 个 Qt include 记号，全是 `-imsvc`，`-external:` / `-I` 各 0）—— 对照臂在 clang 下
  **从来就判不动**（假绿，不是"一直都对"）。只加一个拼法，判据意思不变。
- `test_148_the_session_actions_are_the_library_private`（27 个会话动作从外面不可达）：见证 TU 一次报
  27 条错误，clang 默认 20 条就停（`fatal error: too many errors emitted`），只点了 19 个名字、8 个
  手势从没被看见过。给见证编译加 `-clang:-ferror-limit=0`（只在编译器是 clang 系时；插在编译器后面，
  因为命令行末尾是 `-c -- <source>`）。这是加强：现在 27/27 都被点名。
- `test_02_fixtures`（提交的样机字节 = 当前代码生成的字节）：FMA 收缩。`0.4f - 0.1f*3.0f` 在 cl 的
  `/fp:precise` 下是 `0x3DCCCCCC`，clang 默认收缩成 FMA 得到 `0x3DCCCCCD` —— 22 份 PMX 各有 8 个
  字节（骨权重）因此不同。关掉收缩之后期末账：73 份生成物里 64 份与提交字节逐字节相同（含
  `manifest.json` 与全部 PMX），其余 9 份 `.vmd` 是 manifest 里 `pollution` 登记的**历史负例**
  （它们的相机块按判据要求保留票 24 之前的旧字节序，由 `frozen_sha256` 钉住，不允许重新生成）。
  换源之后别处还有没有数值差：仓里被字节钉住的产品产物只有 `assets/fixtures`（以及它内嵌的冻结表），
  其余数值判据比的是"产品对自己的另一份输出"或 MMD 产物的容差；`test_86_deterministic_relink`、
  `test_06_bake`、`test_24_camera_interp_byte_order`、`test_144`、`test_133`、`test_148` 与
  `test_02_fixtures` 一起点名跑过：59 / 59 绿（270 s）。看不见的地方照实说：没有对全部产品输出做逐位
  比较（那需要一份 cl 基线二进制，而 cl 从这一票起不再可构建）。

**顶层多 enable 一个语言的副作用**（照实报）：configure 只多四行（`The C compiler identification`、
`Detecting C compiler ABI info` ×2、`Check for working C compiler`）；configure 31.0 s，改动前
31.8 s（同一台机器、同一份 CMake，差异在噪声里）；`MMDM_MSVC_RUNTIME_LIBRARY` 与
`mmdm_assert_md_runtime_library()` 照旧成立（configure 打了 `runtime=MultiThreadedDLL`，`/MD` 在
C 的 `FLAGS` 里也是 `-MD`）；C 的编译规则从 `deps = gcc` 变成 `deps = msvc` +
`/showIncludes`。自检档里没有判据读顶层 `CMakeLists` 的形状（`test_run_all_stale_guard` 只把
`CMakeLists.txt` 当文件名词用），所以没有判据跟着改。

**边界与没做的事**

- 改了 `CMakeLists.txt`、`cmake/mmdm_dep_channel.cmake`、`cmake/mmdm_common.cmake`、
  `tests/test_133_*`、`tests/test_144_*` 与 `tests/test_148_*`（前三条与测试三条都是这次批准的
  扩边界）；除此之外只动了自己那几份文件。`third_party/`、`src/`（除 `version_operator.cpp`）、
  `docs/adr/`、`docs/glossary/`、`assets/` 一个字节没动；`tests/test_148` 最后也没改（修在
  `test_144` 的共享 helper 里）。
- `MMDM_VCVARS` 这个名字不留在文档里：`docs/build/windows-toolchain.md` 只说"不需要 vcvars"，不记
  旧旋钮；代码里同样没有它。
- 两处**不在本票文件边界内**的旧文字留给下一步：`tools/saba_harness/README.md` 仍写 `MMDM_VCVARS`
  与 "cl.exe 在 PATH 上"，`tools/verify_saba_harness.py` 的 `build()` 仍只传 cmake/ninja 两个路径、
  没有编译器 `-D` —— 那个 harness 从这一票起大概率编不动（`mise run saba_harness_build` 不在任何
  测试档里，所以没有读数）。`docs/agents/windows-pitfalls.md` 那句"只剩 vcvars 后面那一小段命令行"
  也不再成立。`tests/test_144` 的 `compiler_environment()` docstring 仍提 vcvars（它现在拿的是
  `Toolchain.environment()`：`VCToolsInstallDir` + `LIB`）。
- 没有写 ADR、没有碰词汇表（票 05）；没有动 `tools/ccache_deps.py` 与 `compiler_cache.py` 的启动器链
  （票 05）；没有重新生成任何样机。

**注释清单与理由**（新增的每一处；代码说不出为什么才写）

- `tools/cmake_driver.py`：模块 docstring（"没有捕获下来的环境"与三条解析来源）；`ToolchainMissing`
  的 docstring（label/path/hint 各自是给谁点名用的）；`_wrap_arg`（原有，未改）；`_cmake_path`
  的调用点 docstring（`-D` 为什么用 `/`：CMake 生成的 `set()` 不转义）；`environment()` 的
  docstring（`VCToolsInstallDir` 与 `LIB` 各自顶什么）；`_highest_sdk_version` 的 docstring
  （"三样都在"与只有工具的旧目录这个反例）；`_winsdk_roots` 的 docstring（两个注册表来源）；
  `compiler_present`/`lib_dirs` 的一行说明；`_registry_value`（读不到一律空串）；常量
  `VS_ROOT`/`DEFAULTS`/`VSWHERE`/`POSIX_COMPILERS`/`CLANG_CL` 的 `#:` 注释。
- `mise-tasks/build.py`：`COMPILER_DEFINES`（CMake 把程序名换成绝对路径进缓存）、`cached_equals`
  （为什么按文件比、为什么先试 `.exe`：PATH 上 mise 的 `.cmd` shim 在真的 `clang-cl.exe` 前面，
  而 CMake 认后者）、`declared_clang_version`（读不到就没有可比的那一边）、`compiler_version_note`
  （为什么先看 MZ 两个字节：非 PE 的 `.exe` 会弹模态框；`.cmd`/`.bat` 走 cmd 不受这条限制）。
- `cmake/mmdm_dep_channel.cmake`：新增"一门语言必须在顶层 `project()` 第一次 enable"的结构性边界
  （这是整套落点唯一的弱点，下一门语言若留给子目录开，会静默退回 depfile 通道）。
- `CMakeLists.txt`：C 为什么必须写在这一句 `project()` 里（指向上面那条边界）。
- `cmake/mmdm_common.cmake`：FMA 为什么必须关（`/fp:precise` 不收缩、契约是可复现的字节），
  以及为什么是 `-Xclang` 而不是 `-clang:`（后者让 ccache 静默不缓存）。
- `tests/test_tools_mise_build.py` / `tests/test_tools_mise_test.py`：两个 `make_fake_toolchain`
  的 docstring；`compiler_cache_entries`（值取自假树此刻的解析）；两处 PATH 注释（假工具排在 mise
  工具前面，mise 把自己的追加在后面）；`test_tools_mise_build` 的 module docstring 记票 04 的删与增。
- `tests/test_133_*`：`-imsvc` 那一行（为什么加、不加时对照臂是假绿）。
- `tests/test_144_*`：`-clang:-ferror-limit=0` 那一行（clang 的 20 条上限、为什么插在编译器后面）。
- `src/runtime/version_operator.cpp`：无新增注释（`__clang__` 在前的顺序本身就是代码要说的事）。
- `mise.toml`：`[env]` 的两段注释（PATH 优先/覆盖旋钮的用途）。
- `docs/build/windows-toolchain.md`：整篇重写，没有"注释"。
