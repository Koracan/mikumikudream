# clang-cl 迁得动吗：三格结论与读数

这份文件是一次**判定**的记录，不是迁移施工。它回答三件事：换 clang-cl 能不能删掉 `tools/ccache_deps.py`、
能不能让 vcvars 离开流程、以及整仓换编译器的代价与风险。

基线 `main` = `bcc7bdc4`。机器上的工具：clang 23.1.4（mise，conda 风味，`Library/bin/clang-cl.exe`）、
ccache 4.14.2、ninja 1.13.2、CMake 4.3.1-msvc1、VS 18 / cl 14.51.36231、Windows SDK 10.0.26100.0。

原始读数都在 `logs/`，逐份对应下文的小节；可一键复现的脚本在 `spike/`。
日志里的绝对路径是这台机器的，常量写在脚本头上，换机器要改。

## 结论三格

| 问题 | 一句话 |
|---|---|
| clang-cl 能不能删掉 `tools/ccache_deps.py` | **能，但必须同时把依赖通道从 depfile 换成 `/showIncludes`（`deps = msvc`）。** CMake 4.3.1 给 clang-cl 写的是 depfile 通道（`deps = gcc` + `-clang:-MD`），而 ccache 4.14.2 不认 `-clang:` 前缀 —— 那条规则下**一次都不缓存**。换通道后跨树命中回放的依赖行与树无关（相对、两棵树字面相同），改写器于是多余。只换编译器不换通道，得到的是"没缓存"，不是"没问题"。 |
| clang-cl 能不能让 vcvars 离开流程 | **能。** 无 vcvars、无 `INCLUDE`/`LIB`，只靠一串参数就编过、链上、跑起来（rc=0，1.61 s）。代价是 MSVC 的头/库/`link.exe` 依旧是硬依赖（mise 的 clang 包不带 lld），要自己用 `vswhere` 解析那几条路径。vcvars 本身冷 13.4–13.7 s、热 0.000 s —— 是"每次工具链身份变化付一次"的代价，不是每次构建。 |
| 换工具链的代价 | **产品源码约 1 处改动**（`version_operator` 的编译器自称）。真实仓库 configure **通过**；`mmdm_report` 闭包 189/194 边编过，硬失败只在 **vendored Bullet 2.76 的两个 TU**（一个 flag + 一处补丁 + vendor manifest）；产品代码 16 行 warning / 0 error，全是 CRT 弃用通知与一处格式化截断，成因是仓库不传 `/W` 而 clang 默认比 cl 的 `/W1` 爱说话。Qt 门槛**通过**。 |
| 建议 | **换**，顺序是「换通道 → 换编译器 → 删改写器」。改写器的删除是换编译器的**最后一步**：只要还有任何配置走 `cl`，它就得留（cl 的引号包含永远印绝对路径）。 |

## 为什么会有这个疑问

本仓用 MSVC `cl` + ccache。跨工作树命中时，ccache 会把填这一条记录的那棵树写进 stdout 的
`/showIncludes` 文本原样回放，于是这份对象的 `.ninja_deps` 里记下别的树的路径；树一删，那条边每次都判脏
（ADR-0056）。现在的补丁是启动器链上的一段改写器（`tools/ccache_deps.py`），每次编译付一次 Python 启动。

要判定的是另一条路：clang 记的是"**打开这个头时用的拼法**"，而 ccache 的 `CCACHE_BASEDIR` 会把命令行里的
`-I D:\...\<tree>\third_party` 改写成 `-I..\..\third_party` 再执行。若 clang 照着改后的拼法印，依赖行在每棵树里
字面相同，回放天然成立 —— 改写器就可以整段删掉。

---

## 第一段：三文件 toy 工程（t1 / t2 两棵树）

`spike/populate.py` 生成两棵布局逐字相同、绝对路径不同的树：`src/main.cpp` 里一个引号包含
（`#include "local.h"`，找在包含者同目录）、一个经 `-I <tree>\third_party` 找到的头
（`#include <dep/dep.h>`）、一个系统头（`<cstdio>`）。每棵树自己的 `CCACHE_BASEDIR`、
`CCACHE_NOHASHDIR=true`，启动器就是裸 ccache —— **没有套** `tools/ccache_deps.py`。

### 读数 1：CMake 给 clang-cl 写的是 depfile 通道 —— `logs/a-cmake-rule-clang-cl.txt`

```
rule CXX_COMPILER__toy_unscanned_Release
  depfile = $DEP_FILE
  deps = gcc
  command = ${LAUNCHER}${CODE_CHECK}...\clang-cl.exe  /nologo -TP $DEFINES $INCLUDES $FLAGS -clang:-MD -clang:-MT$out -clang:-MF$DEP_FILE /Fo$out /Fd$TARGET_COMPILE_PDB -c -- $in
```

`deps = gcc` + `-clang:-MD`，不是 cl 的 `/showIncludes`。**这条一出来就否掉了"照 CMake 默认规则换编译器"。**

### 读数 2：ccache 4.14.2 不认 `-clang:`，这条规则下零缓存 —— `logs/b-ccache-refuses-clang-md.txt`

```
Compiler type: clang-cl
Compiler option -clang:-MD is unsupported
Compiler option -clang:-MTCMakeFiles\toy.dir\src\main.cpp.obj is unsupported
Compiler option -clang:-MFCMakeFiles\toy.dir\src\main.cpp.obj.d is unsupported
Result: unsupported_compiler_option

Cacheable calls:      0 /   1 ( 0.00%)
Uncacheable calls:    1 /   1 (100.0%)
```

同一份日志里还有一条反证：`CCACHE_IGNORE_OPTIONS` 把这三个选项列出来也救不回来（`Cacheable calls: 0 / 2`）。
编译照跑，缓存静默失效。

### 读数 3：`/showIncludes` 通道下回放与树无关 —— `logs/c-showincludes-cross-tree.txt`

手写一份与 CMake 给 `cl` 写的同形规则（`spike/gen_ninja.py`：`deps = msvc` + `msvc_deps_prefix`）。
t1 冷缓存时经 ccache 跑这条边（miss，编译器说话），再用同一缓存跑 t2 的同一条边（direct hit，ccache 回放）：

```
## step 1: t1, cold cache (miss)                     rc=0  include-lines=15
Note: including file: ..\src\local.h
Note: including file: ..\third_party\dep/dep.h
Note: including file: C:\Program Files\Microsoft Visual Studio\...\include\cstdio
...

## step 3: t2, same cache, CCACHE_BASEDIR=t2 (hit)   rc=0  include-lines=15
Note: including file: ..\src\local.h
Note: including file: ..\third_party\dep/dep.h
Note: including file: C:\Program Files\Microsoft Visual Studio\...\include\cstdio
...

## ccache -s
Cacheable calls:      4 /   4 (100.0%)
  Hits:               3 /   4 (75.00%)
    Direct:           3 /   3 (100.0%)
  Misses:             1 /   4 (25.00%)
```

两棵树逐行相同。t2 的依赖表因此全是本树的，且连跑两次都干净：

```
## ninja -C t2 -t deps
obj/main.obj: #deps 8, deps mtime 8145558938840633 (VALID)
    ..\..\..\..\..\..\..\..\..\..\..\..\..\..\Windows Kits\10\include\10.0.26100.0\ucrt\corecrt.h
    ...
    ..\src\local.h
    ..\third_party\dep\dep.h

## ninja -C t2 -t deps | grep -i t1
(grep exit 1 — 1 means no match)

## two builds in a row
ninja: no work to do.
--- second ---
ninja: no work to do.
```

机理一句话：clang 印的是拼法，ccache 把 `-I` 与源文件都抹成相对 cwd，**引号包含**（按包含者目录解析）
于是也跟着相对 —— 这正是它与 cl 的分界。顺带一条：clang-cl 的依赖行打在 **stderr**（cl 打 stdout），
ninja 合并两路读取所以照常工作，但只扫 stdout 的改写器根本看不见它们。

### 读数 4：同一份 toy 换回 `cl` 就复现病 —— `logs/d-cl-control-leak.txt`

只换编译器（同一批 flag、同一套 ccache 设置、同样两棵树）：

```
## step 1: t1 (miss), cl 原始输出
注意: 包含文件:  D:\...\t1\src\local.h        ← 引号包含：绝对是 t1 的
注意: 包含文件:  ..\third_party\dep/dep.h      ← 经 -I 找到的：相对
...

## step 6: ninja -C t2 -t deps   (t2 是命中取用之后)
obj/main.obj: #deps 6, ...
    ..\third_party\dep\dep.h
    ..\..\t1\src\local.h

## step 7: ninja -C t2 -t deps | grep -i t1
    ..\..\t1\src\local.h
(grep exit 0 — 0 means it found a line of the other tree)
```

**这份 toy 用 cl 能复现 ADR-0056 的病，用 clang-cl 不能。唯一变量是编译器。**

### 候选通道对照

| 通道 | 拼法 | ccache 4.14.2 | 结论 |
|---|---|---|---|
| cl + `/showIncludes`（今天） | 引号包含**绝对**，`-I` 找的相对 | 缓存、回放原字节 | 需要改写器（ADR-0056） |
| clang-cl + depfile（CMake 默认） | 拼法保真（绝对进绝对出，相对进相对出） | **不缓存**（`-clang:` 不支持） | 死路，除非 ccache 认这个前缀 |
| clang-cl + `/showIncludes` | 拼法保真，且 base_dir 令其相对 | 缓存、回放原字节 | **推荐**：跨树天然成立，改写器多余 |
| sccache 0.18.0（上一轮量过，本次未重跑） | 回放**全部**绝对路径 | 跨树命中成立，但 `Base directories (none)`，`SCCACHE_BASEDIR` 无效 | 比 ccache 更差，不解决任何事 |

sccache 那一行的读数来自上一轮现场（同一个 toy，clang-cl + `/showIncludes`：t2 的依赖表同时出现
`..\..\t1\src\local.h` 与 `..\..\t1\third_party\dep\dep.h`）。它的日志随上一份工作树丢了，
这次按"只要够支撑结论"的边界没有重跑；结论不受影响，因为它只会更差。

---

## 第二段：真实仓库

配置：独立 build 目录，参数照 `mise-tasks/build.py` 的形状，只把编译器换成 clang-cl，另加
`-DCMAKE_CXX_DEPFILE_FORMAT=msvc -DCMAKE_C_DEPFILE_FORMAT=msvc`（为后面换 `/showIncludes` 做准备）。

**配置阶段不是门槛**：exit 0，19.6 s，Qt 判据过、GUI 开、Python3 与 vendored Alembic 全找到。
`cmake/` 里那些 `if(MSVC)` / `if(NOT MSVC)` 门对 clang-cl 都放行（CMake 对 MSVC 兼容前端仍置 `MSVC`）。

### 读数 5：真实仓库换通道后，缓存起来、依赖表干净 —— `logs/e-real-repo-showincludes.txt`

CMake 4.3.1 即使 `DEPFILE_FORMAT=msvc` 也**仍留着** `-clang:-MD -clang:-MT$out -clang:-MF`（悬空的
`-clang:-MF` 会吃掉后面的 `/Fo...`），而 `-DCMAKE_DEPFILE_FLAGS_CXX=-showIncludes` 与在 `project()`
之后 `set()` 都不生效。所以这一份读数是在**生成的** `rules.ninja` 上手工补完通道（`cmake/` 一个字节没动，
原件留在 `rules.ninja.orig`）：

```
## 补之前（CMake 写的）
  deps = msvc
  command = ...clang-cl.exe  ... $FLAGS -clang:-MD -clang:-MT$out -clang:-MF /Fo$out ...
## 补之后（31 条规则，0 条残留 -clang:-MD）
  deps = msvc
  command = ...clang-cl.exe  ... $FLAGS /showIncludes /Fo$out ...

## ccache -s
Cacheable calls:    183 / 185 (98.92%)
  Misses:           183 / 183 (100.0%)      <- 冷缓存
Uncacheable calls:    2 / 185 ( 1.08%)      <- 两个必然失败的 vendored TU

## ninja -t deps
   total dep lines:              20992
   lines containing 'Koracan':   0

## 一个产品对象的依赖块
src/report/CMakeFiles/mmdm_report.dir/h1.cpp.obj: #deps 233, ...
    ..\..\..\..\..\..\..\..\..\..\Windows Kits\10\include\...\ucrt\assert.h
    ...

## 第二次构建：只有那两个必失败 TU 重试，产品 TU 一个没重编
[1/7] Building CXX object third_party\bullet-2.76\...\btSerializer.cpp.obj
[2/7] Building CXX object third_party\bullet-2.76\...\btSequentialImpulseConstraintSolver.cpp.obj
```

`0` 那一行是这份判定的关键读数：依赖表里没有任何绝对仓库路径，每条仓库内的依赖都是相对的。

### 目标与失败清单（`mmdm_report`，194 条边）

- 189/194 边编过；失败只有 2 个 **vendored** TU，23 条 error 全在 `third_party/bullet-2.76`。
  - `btSerializer.cpp`：20 条 `error: constant expression evaluates to -79 which cannot be narrowed to type 'unsigned char' [-Wc++11-narrowing]`。
    修法实测：`/clang:-Wno-c++11-narrowing` 一句清零（同一份命令行重跑 rc=0、error 0）。
  - `btSequentialImpulseConstraintSolver.cpp`：3 条 `error: use of overloaded operator '-' is ambiguous (operand type 'btSimdScalar')`。
    不能用 `-W` 抑制，要改源（把 `-solverConstraint.m_angularComponentB` 这类表达式括起来或转型）⇒ 动 vendored 树
    ⇒ 动 `tools/verify_bullet_vendor.py` 那份字节钉。
- 产品代码没有 error。warning 共 25 行：`src/` 16 行（去重 10 处：`getenv` 弃用 7 处、`manifest.cpp(432)` 的
  `strerror`、`motion_edit.cpp(262)` 的 `snprintf` 截断），`third_party`（nanoem）9 行。这些全是
  `_CRT_INSECURE_DEPRECATE` / `_CRT_DEPRECATE_TEXT` 的通知，成因是仓库**不传** `/W`
  （实测规则里的 `FLAGS = /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD /utf-8`），cl 于是用
  `/W1`，而 clang 默认就对弃用声明说话。加 `-Wno-deprecated-declarations` 或 `_CRT_SECURE_NO_WARNINGS` 即静音。
- `/utf-8`、`/external:W0`、`/EHsc`、`-std:c++17`、`/Zc:*` 一个都没抱怨（没有未知选项、没有 unused argument）。

### 影响面（只读 grep 的结果）

- **产品源码几乎零改动**：`src/` 下 `__try/__except`、`__declspec`、`#pragma comment(lib`、`#pragma warning`、
  `_aligned_malloc`、`__asm`、`__int64`、`__forceinline`、`_countof` 全为 0。`_MSC_VER` 只有两处：
  `src/report/manifest.cpp:997`（`gmtime_s`，clang-cl 定义了 `_MSC_VER`，**不用改**）与
  `src/runtime/version_operator.cpp:24,26`（`"MSVC _MSC_VER=%d (C++17)"`，会把 clang 报成 MSVC，**改 1 处**）。
- **判据与文本里的编译器身份**：`grep -rl 'ccache 4.14.2|cl 14.51|KNOWN_GOOD' tools tests docs` 命中
  `tools/compiler_cache.py`（`KNOWN_GOOD = "ccache 4.14.2 / cl 14.51 (VS 18), MSVC"`）、
  `docs/build/compiler-cache.md`、`docs/adr/0056-...`。启动器链本身被 `tests/test_tools_mise_build.py`
  （`import compiler_cache`，断言 `CMAKE_CXX_COMPILER_LAUNCHER:STRING=` 等）与 `tests/test_tools_mise_test.py`
  钉住 ⇒ 删改写器要改这两个文件。
- **链接与 SDK**：CMake 的 clang-cl 链接规则显式调 MSVC 的 `link.exe`（`cmake -E vs_link_exe --msvc-ver=1951 ... link.exe`）
  加 SDK 的 `rc.exe`/`mt.exe`（见 `logs/g-clang-cl-without-vcvars.txt`）。
- **打包**：`tools/portable_common.py:521` 找 `dumpbin.exe`，`tools/deploy_crt.py` 从 `VC/Redist/MSVC/<版本>` 取 CRT
  ⇒ 便携构建与打包仍然需要 VS。换编译器不会让"机器上必须有 VS"消失，只会让"每次构建要一次 vcvars 环境"消失。
- **依赖完整度不变**：主检出（cl + ccache + 改写器）的 `.ninja_deps` 有 47 329 条依赖，含 `Program Files` 的 **0** 条
  —— MSVC 自己的头本来就不进表（ninja 的 msvc 解析器行为）。clang-cl 那份同样把
  `C:\Program Files\Microsoft Visual Studio\...` 的行丢掉、把 `D:\Windows Kits\...` 留下，**与今天一致，不是回归**。

---

## 第三段：vcvars / 无 vcvars / Qt

### 读数 6：vcvars 的真实代价 —— `logs/f-vcvars-cost.txt`

捕获逻辑在 `tools/cmake_driver.py`（`Toolchain._read_or_capture`，`cmd /c call vcvars64.bat >nul & set` 然后把
环境读回来），落点 `%LOCALAPPDATA%\mikumikudream\toolchain-env\vcvars-<digest>.json`，键是 vcvars 路径 + mtime +
大小 + `ENV_CACHE_VERSION`。用 `MMDM_MACHINE_CACHE` 把它挪到实验目录（真缓存没动），每个读数一个新进程：

```
## cold（每次先删缓存文件）
cold: 13.678 s  (PATH entries 109, INCLUDE 997 chars)
cold: 13.561 s
cold: 13.452 s
## hot（缓存文件在）
hot: 0.000 s
hot: 0.000 s
hot: 0.000 s
```

**结论：vcvars 是"每次工具链身份变化付十几秒、之后 0 ms"的一次性代价（ADR-0050 已经摊平）。**
"vcvars 慢"不是留在 MSVC 的正当理由；真正的理由是耦合（MSVC 不进 mise/PATH，要一个 .bat 才能拿 `INCLUDE`/`LIB`）。

### 读数 7：不跑 vcvars 能不能编过 —— `logs/g-clang-cl-without-vcvars.txt`

**(a) 只给 `INCLUDE`/`LIB`（`vswhere` 拼出 MSVC `include`、SDK `ucrt|um|shared`、`lib\x64`）：编译过，链接挂。**

```
rc=1  wall=1.99 s
clang-cl: warning: unable to find a Visual Studio installation; try running Clang from a developer command prompt [-Wmsvc-not-found]
clang-cl: error: unable to execute command: program not executable
clang-cl: error: linker command failed with exit code 1
```

即这台机器上 clang-cl 自己找不到 VS 18；头/库/链接器都要显式交过去。

**(b) 完全不给 `INCLUDE`/`LIB`，只用参数：编过、链上、跑起来。**

```
rc=0  wall=1.61 s
run rc=0 output='novcvars 42 8'

clang-cl /nologo -std:c++17 /EHsc /O2 --target=x86_64-pc-windows-msvc /Fo<out>\ /Fe<out>\toy.exe
  -imsvc<VS>\VC\Tools\MSVC\14.51.36231\include
  -imsvc<SDK>\Include\10.0.26100.0\ucrt -imsvc<SDK>\Include\10.0.26100.0\um -imsvc<SDK>\Include\10.0.26100.0\shared
  main.cpp
  /link /libpath:<VS>\VC\Tools\MSVC\14.51.36231\lib\x64
        /libpath:<SDK>\Lib\10.0.26100.0\ucrt\x64 /libpath:<SDK>\Lib\10.0.26100.0\um\x64
```

前提只有一条：PATH 里有 `link.exe`（或 lld-link）。**结论：vcvars 可以被"vswhere 解析 + 三个 `-imsvc` +
三个 `/libpath` 参数"替代**，不再需要 `cmd /c call vcvars` 与那份环境快照；换来的是自己维护这几行版本号。

### 读数 8：链接器 —— 同 `logs/g-clang-cl-without-vcvars.txt`

mise 的 clang 23.1.4 包里**没有 lld-link**（`Library\bin -> []`），所以 `-fuse-ld=lld` 在这台机器上不可用
（报的正是 `program not executable`）；而 CMake 的 clang-cl 链接规则写死了 MSVC 的 `link.exe`。
短期继续用 `link.exe`，把"完全不依赖 MSVC 链接器"当后续可选票（要先 `mise use lld`，再改 CMake 侧）。

### 读数 9：Qt ABI 门槛 —— `logs/h-qt-abi.txt`

`find_package(Qt6 REQUIRED COMPONENTS Core)` + `QString`/`QStringList` 的 toy，clang-cl 编、链
`D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`、跑：

```
[1/2] Building CXX object CMakeFiles\qttoy.dir\main.cpp.obj
[2/2] Linking CXX executable qttoy.exe
rc=0  stdout='parts=3 last=Qt size=13'  stderr=''
```

**同一 MSVC ABI，clang-cl 吃得下现有那份 Qt 二进制**（不需要重建 Qt）。

**llvm-mingw 一句话**：ABI 是 MinGW 的（不同的 C++ 运行时、名字修饰、异常模型）⇒ 与 `msvc2022_64` 的 Qt
二进制不兼容 ⇒ 要么自己给 mingw 构建 Qt，要么放弃。判定即可，不必试。

---

## 票（若采纳）

顺序不能倒：**先换通道，再换编译器，最后删改写器**。

**票 A（已完成）** 本判定。验收：`logs/` 里 a–e 五份原始读数可复核。

**票 B：clang-cl 的依赖通道改成 `/showIncludes`。**
改 `cmake/` 一处（clang-cl 时 `CMAKE_CXX_DEPFILE_FORMAT=msvc` + `CMAKE_DEPFILE_FLAGS_CXX=-showIncludes`，
必须在 `project()` 之前生效：`-D` 与事后 `set()` 都改不动，实测）。验收：新工作树构建后
`ninja -t deps` 含树外/别树路径 0 条、第二次 `ninja: no work to do.`、`ccache -s` 的 `Cacheable` 从 0 变成约 99%。
**这一步不能删改写器**：只要还有配置走 `cl`，`cl` 仍需要它。

**票 C：vcvars → 工具链解析。**
`tools/cmake_driver.py` 的 vcvars 捕获换（或加）一条 clang-cl 路径：`vswhere` 找 VS/SDK，按读数 7(b) 那串参数
交给编译与链接。验收：一个没有 vcvars 可用（`MMDM_VCVARS` 指向不存在）的环境也能 `mise run build`，且构建墙钟没有回退。

**票 D：第三方扫一遍。**
`mmdm` / `mmdm_gui` / `bake` / `control` / `eval` / `saba` / `alembic` / `imath` 全目标。每处失败二选一：
一个 `/clang:` flag（Bullet 的 narrowing 属这类），或者打补丁 + 更新 vendor manifest（Bullet 的 `operator-` 二义属这类，
`tools/verify_bullet_vendor.py` 会拦）。验收：全目标 clang-cl 下 0 error。

**票 E：身份与文档，然后才删改写器。**
`version_operator` 的 `__clang__` 分支、`KNOWN_GOOD`、`docs/build/windows-toolchain.md`、
`docs/build/compiler-cache.md`、ADR-0049/0050/0056；`tests/test_tools_mise_build.py` 与
`tests/test_tools_mise_test.py` 里钉住启动器链/configure argv 的断言先改成编译器无关。最后删
`tools/ccache_deps.py` 与 `tools/compiler_cache.py` 的 `DEP_SHIM` 链（收益是 ADR-0056 记下的
+87.7 ms/次、全量 +40.8 s）。

## 风险清单

- vendored 树是字节钉死的：每处补丁都要动 manifest，判据会拦，改动面比"一个 flag"大。
- clang 对 2.76 那代"MSVC 容忍写法"更严。本次只走到 `mmdm_report` 的闭包，其它 vendored 树与 Qt GUI 侧未测，
  这是这张票最大的未知。
- mise 的 clang 包不带 lld ⇒ 短期仍依赖 MSVC 的 `link.exe` + SDK 的 `rc`/`mt` + `dumpbin` + CRT redist：
  "机器上必须有 VS"这条不消失。
- ccache 对 `/clang:` 的支持是上游的事；若走 depfile 通道（更干净的拼法语义），要等 ccache 认这个前缀。
- 换通道会让 ninja 看见编译命令行变了，每棵树要重建一次全部边（缓存键不变，那次几乎全是命中）。

---

## 与上一轮读数的差异（照实记）

上一轮（已随工作树 `.dsh/wt/gclang` 丢失）与本轮的差异：

1. **vcvars 冷读数**：上一轮 11.73–11.83 s，本轮 13.45–13.68 s。同一台机器、同一份 `vcvars64.bat`，只是时段不同。
   结论不变（热都是 0 ms）。
2. **产品代码 warning 数**：上一轮写"2 条"，那是只读了构建日志尾部的错读。完整日志是 25 行：`src/` 16 行（去重 10 处）、
   `third_party` 9 行。这条更正不影响结论（0 error），但它把"换编译器会让产品代码多出一堆警告"这件事摊开了：
   成因是仓库不传 `/W`，clang 默认比 cl 的 `/W1` 爱说话。
3. **log c 的第一版作废重跑**：第一次跑脚本时 `obj\` 目录还没被创建，replay 那一步编译失败，日志里 section 1/3 是
   `unable to open output file`。现在的 `c-showincludes-cross-tree.txt` 是重跑后的干净版本（两处 `include-lines=15`）。
4. **sccache 与"CMake `DEPFILE_FORMAT=msvc` 仍留 `-clang:-MD`"这两条**：上一轮量过，本轮没有重跑（按
   "只要够支撑结论"的边界）。数字见正文对照表与读数 5 的说明。
5. 其余数字**逐字复现**：`Cacheable 183 / 185 (98.92%)`、`total dep lines 20992`、
   `lines containing 'Koracan' 0`、`189/194`、23 条 error、两棵树依赖行相对且字面相同、
   `ninja: no work to do.`。

## 复现

```
# 0) 环境快照（run.py 要它；这份 env.txt 是机器产物，不进仓库）
cd .dsh/lab/clang-spike && cmd /c spike/capture_vcvars.bat > env.txt

# 1) toy 两棵树 + 两份规则
python spike/populate.py t1 && python spike/populate.py t2
python spike/gen_ninja.py t1 msvc ccache && python spike/gen_ninja.py t2 msvc ccache
python spike/gen_ninja.py t1 msvc-cl ccache && python spike/gen_ninja.py t2 msvc-cl ccache

# 2) 读数（脚本按 logs/ 的相对位置写盘）
bash spike/make_log_b.sh      # ccache 拒绝 -clang:（读数 a 由 CMake configure 产生，见脚本头注释）
bash spike/make_log_c.sh      # /showIncludes 通道的跨树证据
bash spike/make_log_d.sh      # cl 对照
bash spike/make_log_e.sh      # 真实仓库（需要先 configure，见脚本头注释）
bash spike/make_log_f.sh      # vcvars 冷/热
bash spike/make_log_g.sh      # 无 vcvars
bash spike/make_log_h.sh      # Qt ABI
```

脚本里的编译器/VS/SDK 路径是这台机器上的常量，换机器改脚本头。
