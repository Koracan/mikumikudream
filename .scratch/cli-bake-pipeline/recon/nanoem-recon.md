# nanoem 可行性侦察报告

- 侦察日期：本机实测（VS Community 2026/18.7，MSVC 19.51.36248 x64，Windows SDK 10.0.26100.0，CMake 4.3.1-msvc1，Ninja 1.13.2）
- 工作目录：`D:\Koracan\source\cpp\mikumikudream\.dsh\vendor`（全部产物只落在这里，未触碰任何 tracked 文件）
- 结论一句话：**可用，但代价是「写侧不能用」** —— 读侧（PMX/PMD/VMD/NMD）建议用 nanoem；写侧（PMX/VMD 序列化）必须自研，否则 PMX 2.1 软体模型会被写坏，且无法满足语义无损要求。
- 所有证据文件：`.dsh\vendor\logs\attempt{1,2,3}.log`、`.dsh\vendor\logs\recon{,2,3,4,5,6}.log`、harness 源码 `.dsh\vendor\harness\recon{,2,3,4,5,6}.c`、crafted 样本 `.dsh\vendor\out\*.pmx`、`.dsh\vendor\out\*.vmd`。

---

## 1. Clone、commit、开关、依赖、许可

### 1.1 Commit SHA

```
$ git clone --recurse-submodules https://github.com/hkrn/nanoem.git nanoem
$ cd nanoem && git log -1 --format="%H%n%ci%n%s"
30acffaa29f5d2eb9e997d69418f2e4b97b5894f
2025-03-03 23:19:54 +0000
Bump EmbarkStudios/cargo-deny-action from 2.0.6 to 2.0.7 (#588)
$ git describe --tags --always
v34.10.0-134-g30acffa
```

生成的 `version.c` 里 `nanoemGetVersionString()` 返回 `"v34.10.0-134-g30acffa"`（见 `.dsh\vendor\logs\version.c.txt`）。

子模块全部拉取成功（`--recurse-submodules`，含 protobuf-c / parson 不在子模块内见下），clone 无失败。

### 1.2 CMake 开关全表

`cmake/` 目录**没有** options 文件，只有辅助模块：

```
$ ls nanoem/cmake
CodeCoverage.cmake  FindASan.cmake  FindDirectX.cmake  FindMSan.cmake  FindTSan.cmake
FindUBSan.cmake  GetGitRevisionDescription.cmake  GetGitRevisionDescription.cmake.in
bullet-2.75.diff  bullet-2.76.diff  glslang.diff  icu-data-filter.json  msan-blacklist.in  zlib.diff
```

顶层 `CMakeLists.txt:16-45` 的 `option()` 全表（★ = 影响核心库能否只构建）：

| option | 默认 | 作用 |
|---|---|---|
| **`NANOEM_MINIMAL`** ★ | OFF | `Builds nanoem library only.` 只构建 lib，不建 emapp/sapp/win32/macos/qt/glfw/test |
| `NANOEM_ENABLE_ASAN` | OFF | ASan |
| `NANOEM_ENABLE_BLENDOP_MINMAX` | ON | 只在 sokol/emapp 里用 |
| `NANOEM_ENABLE_COVERAGE` | OFF | gcov |
| `NANOEM_ENABLE_DEBUG_ALLOCATOR` | OFF | 调试分配器 |
| `NANOEM_ENABLE_DEBUG_LABEL` | OFF | 调试标签 |
| `NANOEM_ENABLE_GLFW` | OFF | GLFW app |
| `NANOEM_ENABLE_IMGUI_INDEX32` | ON | emapp |
| `NANOEM_ENABLE_IMGUI_FILE_DIALOG` | OFF | emapp |
| `NANOEM_ENABLE_LOGGING` | OFF | spdlog |
| `NANOEM_ENABLE_LTO` | OFF | LTO |
| `NANOEM_ENABLE_MIMALLOC` | OFF | mimalloc 分配器 |
| `NANOEM_ENABLE_MSAN/TSAN/UBSAN` | OFF | sanitizer |
| `NANOEM_ENABLE_NANOMSG` | ON | 只在 emapp（IPC） |
| `NANOEM_ENABLE_OPTICK` | OFF | profiler |
| `NANOEM_ENABLE_PEDANTIC_WARNINGS` | OFF | /W4 |
| **`NANOEM_ENABLE_QT`** ★ | OFF | Qt 应用（`find_package(Qt5Core REQUIRED)`，CMakeLists.txt:365-367） |
| `NANOEM_ENABLE_SDEF` | ON | SDEF 变形 |
| `NANOEM_ENABLE_SENTRY_SDK` | OFF | 崩溃上报 |
| `NANOEM_ENABLE_SHADER_OPTIMIZED` | ON | 着色器优化 |
| `NANOEM_ENABLE_SOFTBODY` | OFF | emapp 物理软体渲染 |
| `NANOEM_ENABLE_STATIC_BUNDLE_PLUGIN` | OFF | 插件 |
| `NANOEM_ENABLE_TBB` | ON | 只在 emapp |
| `NANOEM_ENABLE_TEST` | OFF | Catch2 单测 |
| `NANOEM_ENABLE_UPDATE_CREDITS` | OFF | credits |
| `NANOEM_ENABLE_PLUGIN_WASM` | OFF | Rust 插件 |
| `NANOEM_ENABLE_PROTOC` | OFF | 用 protoc-c 重新生成 `motion.pb-c.c` |
| `SOKOL_ENABLE_DEBUG` | OFF | sokol |

`nanoem/CMakeLists.txt:3-10` 里的**核心库级**开关（这些才是真正决定编译进 `nanoem.lib` 什么）：

| option | 默认 | 作用 |
|---|---|---|
| `NANOEM_ENABLE_MUTABLE` ★ | ON | `ext/mutable.c` + `ext/converter.c` → **写侧（SaveToBuffer）全靠它** |
| `NANOEM_ENABLE_JSON` | ON | `ext/json.c` + 内置 parson（`nanoem/ext/parson`，**源码直接 vendored，不是子模块**） |
| **`NANOEM_ENABLE_BULLET`** ★ | ON | `ext/physics_bullet.cc`，需要预先 bootstrap 的 bullet3 + glm |
| `NANOEM_ENABLE_ICU` | OFF | ICU 字符串转换（否则 Win32 用 `ext/mbwc.c`） |
| **`NANOEM_ENABLE_NMD`** ★ | ON | `ext/motion.c` + **protobuf-c** |
| `NANOEM_ENABLE_DOCUMENT` | ON | `ext/document.c`（PMM 文档） |
| `NANOEM_ENABLE_OPENMP` | OFF | OpenMP |
| `NANOEM_ENABLE_FUZZER` | OFF | libFuzzer fuzz 目标 |

### 1.3 依赖清单（针对「核心库」）

| 依赖 | 是否核心库必需 | 证据 |
|---|---|---|
| **protobuf-c** | **只有 NMD 格式需要，可选** | `nanoem/CMakeLists.txt:37-48`：`add_library(protobuf-c STATIC ...)` 位于 `if(NANOEM_ENABLE_NMD)` 内；`grep -rn NANOEM_ENABLE_NMD` 只有 `nanoem/CMakeLists.txt` + `emapp/src/Motion.cc:31`；`nanoem/ext/motion.c:12: #include "./motion.pb-c.c"` |
| **Bullet3 + glm** | **默认 ON，会拦住 configure，应关闭** | `nanoem/CMakeLists.txt:58-86`，路径 `dependencies/bullet3/out/<sys>/<compiler>/<arch>/release/install-root`，子模块已 clone 但**未编译** → `BULLET_INCLUDE_DIR NOTFOUND` |
| **zlib** | 核心库不需要 | `grep -rn zlib nanoem/*.c nanoem/ext/*` → 无输出；只有 `emapp/CMakeLists.txt:320-323` |
| **Qt5** | 核心库不需要 | 只在 `NANOEM_ENABLE_QT`/非 minimal 时（`nanoem/CMakeLists.txt:100-104` 才用 `Qt5::Core`）；默认 OFF |
| **nanomsg / TBB / mimalloc / spdlog / glslang / SPIRV-* / imgui / sokol / l-smash / minizip / catch2** | 核心库不需要 | 全部只在 `if(NOT NANOEM_MINIMAL)` 的分支下（`CMakeLists.txt:408-430`）或对应 option 下 |
| **parson** | 随源码自带 | `nanoem/ext/parson/parson.{c,h}`，`git submodule status dependencies/parson` → 不存在 |
| **Win32 API** | 需要（Windows 上默认） | `nanoem/CMakeLists.txt:126-129`：`elseif(WIN32)` → `ext/mbwc.c` + `NANOEM_ENABLE_MBWC WIN32_LEAN_AND_MEAN VC_EXTRALEAN NOMINMAX` |

**结论：核心库的真实依赖 = C99 运行时 + （Windows）Win32 API，别的都是可选。** 这一点对 ADR-0002「无 Qt」是成立的。

### 1.4 许可证文件

```
D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\nanoem\LICENSE.md
D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\nanoem\LICENSE.MIT      (= nanoem 组件本体)
D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\nanoem\LICENSE.MPL      (= emapp/win32/macos/glfw/sapp)
```

`LICENSE.md` 全文：

```
# About License

- nanoem component is licensed under [MIT/X11 License](LICENSE.MIT).
- emapp/win32/macos/glfw/sapp components are licensed under [Mozilla Public License](LICENSE.MPL).
```

`LICENSE.MIT` 首行：`Copyright (c) 2015-2021 hkrn`。**只取 `nanoem/` 核心 → MIT，干净可用；一旦带 emapp 就是 MPL-2.0。**

---

## 2. 只构建核心库：确切可用的 configure 命令与结果

### 2.1 失败的那一次（attempt1）：只加 NANOEM_MINIMAL

命令（`.dsh\vendor\attempt1.bat`）：

```bat
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
set "CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
set "PATH=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
"%CMAKE%" -S nanoem -B build-attempt1 -G Ninja -DCMAKE_BUILD_TYPE=Release -DNANOEM_MINIMAL=ON
```

结果（`.dsh\vendor\logs\attempt1.log`）：

```
-- The C compiler identification is MSVC 19.51.36248.0
-- Check for working C compiler: C:/Program Files/Microsoft Visual Studio/18/Community/VC/Tools/MSVC/14.51.36231/bin/Hostx64/x64/cl.exe - skipped
-- [global] target architecture is x86_64 and compiler is vs2022
-- [nanoem] JSON extension is enabled
-- [nanoem] mutable API extension is enabled
-- [nanoem] NMD motion extension is enabled
-- [nanoem] PMM document extension is enabled
-- [nanoem] Win32 API unicode string conversion is enabled
-- [nanoem] bullet is located at .../nanoem/dependencies/bullet3
-- [nanoem] physics simulation using bullet extension is enabled
-- Configuring done (6.2s)
CMake Error: The following variables are used in this project, but they are set to NOTFOUND.
D:/.../nanoem/nanoem/BULLET_INCLUDE_DIR
   used as include directory in directory D:/.../nanoem/nanoem
-- Generating done (0.1s)
CMake Generate step failed.
EXITCODE=1
```

**失败点唯一：bullet 扩展。** 注意 configure 阶段就已经把 `NANOEM_MINIMAL` 生效了（emapp/sapp/win32 的 `-- [xxx]` 消息一个都没有），失败发生在 generate 阶段。

### 2.2 成功的那一次（attempt2）：确切可用命令

`.dsh\vendor\attempt2.bat`（这就是「确切可用的 configure 命令」）：

```bat
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat"
set "CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
set "PATH=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
cd /d "D:\Koracan\source\cpp\mikumikudream\.dsh\vendor"

"%CMAKE%" -S nanoem -B build-attempt2 -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF

"%CMAKE%" --build build-attempt2 --parallel
```

结果（`.dsh\vendor\logs\attempt2.log`）：

```
-- [global] target architecture is x86_64 and compiler is vs2022
-- [nanoem] JSON extension is enabled
-- [nanoem] mutable API extension is enabled
-- [nanoem] NMD motion extension is enabled
-- [nanoem] PMM document extension is enabled
-- [nanoem] Win32 API unicode string conversion is enabled
-- Configuring done (6.7s)
-- Generating done (0.1s)
CONFIGURE_EXIT=0
...
[10/12] Building C object nanoem\CMakeFiles\nanoem.dir\ext\mutable.c.obj
[11/12] Building C object nanoem\CMakeFiles\nanoem.dir\nanoem.c.obj
[12/12] Linking C static library nanoem\nanoem.lib
BUILD_EXIT=0
```

**没有改任何上游源码。** 唯一需要的「本地选项」是 `-DNANOEM_ENABLE_BULLET=OFF`。

注意：CMake **4.3.1 并没有拒绝**这个项目（上游 `CMakeLists.txt:2` 是 `cmake_minimum_required(VERSION 3.5)`，正好在 4.x 的硬拒绝线 3.5 上），只有 deprecation 警告：

```
CMake Warning (dev) at CMakeLists.txt:1 (project):
  cmake_minimum_required() should be called prior to this top-level project() call.
CMake Deprecation Warning at CMakeLists.txt:2 (cmake_minimum_required):
  Compatibility with CMake < 3.10 will be removed from a future version of CMake.
```

（任务描述里「cmake 4.x 会硬性拒绝 < 3.5」在本项目上**不适用**；实测 3.5 被接受。）

### 2.3 变体：连 protobuf-c 一起去掉（attempt3）

```bat
"%CMAKE%" -S nanoem -B build-attempt3 -G Ninja -DCMAKE_BUILD_TYPE=Release ^
    -DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF -DNANOEM_ENABLE_NMD=OFF
"%CMAKE%" --build build-attempt3 --parallel
```

```
[9/9] Linking C static library nanoem\nanoem.lib
CONFIGURE_EXIT=0  BUILD_EXIT=0
```

**VMD 读写不受影响**：`nanoemMotionLoadFromBufferVMD` 在 `nanoem/nanoem.c:6671`（核心 nanoem.c，不在 NMD 的 `ext/motion.c` 里）。`NANOEM_ENABLE_NMD=OFF` 只砍掉 NMD 格式（`ext/motion.c:786 nanoemMotionLoadFromBufferNMD`）和 protobuf-c。

### 2.4 构建出的 target（证明「只构建核心库」）

`cmake --build build-attempt2 --target help`：

```
nanoem: phony
nanoem.lib: phony
protobuf-c: phony
protobuf-c.lib: phony
docs/... (只有 configure_file)
```

**没有 emapp / sapp / win32 / qt / glfw / nanoem_test / fuzz_* 任何 target。**

---

## 3. 最小失败面 & 裁剪开关核实

| 假设的失败原因 | 实测结论 |
|---|---|
| protobuf-c 缺？ | **不是失败原因**。protobuf-c 源码在子模块里自带（`dependencies/protobuf-c/protobuf-c/protobuf-c.c`），MSVC 14.51 编译通过（`[3/12] Building C object ... protobuf-c.c.obj`）。而且它**可以完全裁掉**：`-DNANOEM_ENABLE_NMD=OFF` 就不建它，也不链接它。 |
| `cmake_minimum_required` 太老？ | **不是**。上游是 3.5，CMake 4.3.1 接受，只 warning。 |
| MSVC 14.51 太新？ | **不是**。`MSVC 19.51.36248.0` + SDK 10.0.26100.0 全库编译通过，只有 C4996(strncpy) 1 条 + 大量 C4267(size_t→int) 警告，无 error。 |
| **真正的最小失败面** | `NANOEM_ENABLE_BULLET=ON`（默认）需要预先 bootstrap 的 bullet3。**一个 `-D` 就解决。** |

**「NMD 格式才需要 protobuf-c」——核实：成立。**
- `nanoem/CMakeLists.txt:37-48`：`add_library(protobuf-c ...)`、`NANOEM_COMPILE_DEFINITIONS += NANOEM_ENABLE_NMD`、`NANOEM_EXTRA_SOURCES += ext/motion.c`、`NANOEM_LINK_LIBRARIES += protobuf-c` **全部**在 `if(NANOEM_ENABLE_NMD)` 里。
- 除 CMake 本身外，`NANOEM_ENABLE_NMD` 这个宏只在 `emapp/src/Motion.cc:31` 被用（`#ifdef NANOEM_ENABLE_NMD`）。
- `nanoem/ext/motion.c:12` 直接 `#include "./motion.pb-c.c"`，`motion.c:799` 用 `nanoem__motion__motion__unpack`。
- VMD 路径在 `nanoem.c`，不含任何 protobuf 引用。

**结论：`-DNANOEM_ENABLE_NMD=OFF` 是干净的裁剪开关，代价只是失去 NMD（nanoem 自有紧凑动作格式）。**

---

## 4. 成功后的产物数据

### 4.1 库文件与体积

| 配置 | 产物 | 体积 |
|---|---|---|
| attempt2（NMD=ON） | `.dsh\vendor\build-attempt2\nanoem\nanoem.lib` | **2,304,842 B = 2.20 MiB** |
| attempt2（NMD=ON） | `.dsh\vendor\build-attempt2\nanoem\protobuf-c.lib` | 68,356 B = 66.8 KiB |
| attempt3（NMD=OFF） | `.dsh\vendor\build-attempt3\nanoem\nanoem.lib` | **2,022,702 B = 1.93 MiB** |

→ protobuf-c + NMD 的增量成本 ≈ **0.27 MiB**，非常便宜。

### 4.2 include 路径

```
D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\nanoem\nanoem          (nanoem.h, nanoem_p.h, khash.h)
D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\nanoem\nanoem\ext      (mutable.h, motion.h, document.h, json.h, mbwc.h, ...)
```

include 时写 `#include "nanoem.h"` + `#include "ext/mutable.h"`（`-I ...\nanoem\nanoem`）。**消费者不需要任何 `-D`**：所有 `target_compile_definitions(nanoem PRIVATE ...)` 都是 PRIVATE（`nanoem/CMakeLists.txt:152`）。

⚠️ 静态构建**没有 install 规则**：`install(TARGETS nanoem ...)` 在 `if(BUILD_SHARED_LIBS)` 内（`nanoem/CMakeLists.txt:155-166`）。所以要么 `add_subdirectory`，要么直接把 `build-attempt2/nanoem/nanoem.lib` 当预编译库接。

### 4.3 源文件数量与 LOC（真正参与 minimal 构建的）

attempt2 编译 10 个 TU（9 个进 nanoem.lib + 1 个 protobuf-c.lib）：

```
nanoem.c.obj  ext/mutable.c.obj  ext/converter.c.obj  ext/document.c.obj
ext/json.c.obj  ext/parson/parson.c.obj  ext/mbwc.c.obj  ext/motion.c.obj  version.c.obj
[protobuf-c] dependencies/protobuf-c/protobuf-c/protobuf-c.c.obj
```

attempt3（NMD=OFF）8 个 TU，无 motion.c / protobuf-c.c。

行数（`wc -l`）：

| 文件 | LOC |
|---|---|
| `nanoem/nanoem.c`（PMX/PMD/VMD 读取 + 全部 getter） | 7,390 |
| `nanoem/nanoem.h`（公开 API） | 4,488 |
| `nanoem/nanoem_p.h`（私有结构与 inline 工具） | 1,484 |
| `nanoem/khash.h`（内嵌哈希表） | 617 |
| `nanoem/ext/mutable.c`（**全部写侧**） | 8,851 |
| `nanoem/ext/mutable.h` | 4,880 |
| `nanoem/ext/document.c` / `.h`（PMM） | 7,052 / 3,780 |
| `nanoem/ext/motion.c`（NMD）+ `motion.pb-c.c` | 1,935 + 3,795 |
| `nanoem/ext/json.c` / `converter.c` / `mbwc.c` | 609 / 669 / 359 |
| `nanoem/ext/parson/parson.{c,h}`（vendored） | 1,769 / 222 |
| **合计（含 NMD）** | **≈ 49,362 行** |

版本字符串：`nanoemGetVersionString() == "v34.10.0-134-g30acffa"`。

---

## 5. API 侦察（最关键）

> 所有签名均从头文件原样抄出，给出 `文件:行号`。**注意：写侧 API 全部在 `ext/mutable.h`，`nanoem.h` 里一个 Save 函数都没有**（`grep -n "SaveToFile\|SaveToBuffer" nanoem/nanoem.h` → 无匹配）。

### 5.0 一次完整往返需要的最小 API 调用序列（本机实测可编译可运行）

```c
/* 1. 字符串工厂（Win32） */
nanoem_unicode_string_factory_t *factory = nanoemUnicodeStringFactoryCreateEXT(&status);
/* 2. 读入文件字节 -> 只读缓冲（不拷贝，data 必须活到 destroy） */
nanoem_buffer_t *buffer = nanoemBufferCreate(data, length, &status);
/* 3. 解析 */
nanoem_model_t *model = nanoemModelCreate(factory, &status);
nanoemModelLoadFromBufferPMX(model, buffer, &status);
nanoem_buffer_destroy / nanoemBufferDestroy(buffer);
/* 4. 包一层 mutable（引用原对象）*/
nanoem_mutable_model_t *mm = nanoemMutableModelCreateAsReference(model, &status);
nanoem_mutable_buffer_t *mb = nanoemMutableBufferCreate(&status);
nanoemMutableModelSaveToBuffer(mm, mb, &status);
/* 5. 取字节 */
nanoem_buffer_t *out = nanoemMutableBufferCreateBufferObject(mb, &status);
const nanoem_u8_t *p = nanoemBufferGetDataPtr(out);
nanoem_rsize_t n   = nanoemBufferGetLength(out);
```

### 5.1 PMX 读取

| 函数 | 头文件位置 | 实现位置 |
|---|---|---|
| `nanoem_bool_t nanoemModelLoadFromBufferPMX(nanoem_model_t *model, nanoem_buffer_t *buffer, nanoem_status_t *status);` | **nanoem/nanoem.h:2988-2989** | nanoem/nanoem.c:4836 |
| `nanoem_bool_t nanoemModelLoadFromBufferPMD(nanoem_model_t *model, nanoem_buffer_t *buffer, nanoem_status_t *status);` | nanoem/nanoem.h:2977-2978 | nanoem/nanoem.c:4816 |
| `nanoem_bool_t nanoemModelLoadFromBuffer(nanoem_model_t *model, nanoem_buffer_t *buffer, nanoem_status_t *status);`（先 PMX 后 PMD 自动识别） | nanoem/nanoem.h:3024-3025 | nanoem/nanoem.c:4866 |
| `nanoem_model_t *nanoemModelCreate(nanoem_unicode_string_factory_t *factory, nanoem_status_t *status);` | nanoem/nanoem.h:2966-2967 | nanoem/nanoem.c:4802 |
| `void nanoemModelDestroy(nanoem_model_t *model);` | nanoem/nanoem.h:3183 | — |
| `nanoem_buffer_t *nanoemBufferCreate(const nanoem_u8_t *data, nanoem_rsize_t length, nanoem_status_t *status);` | nanoem/nanoem.h:746-747 | — |
| `nanoem_rsize_t nanoemBufferGetLength(const nanoem_buffer_t *buffer);` / `const nanoem_u8_t *nanoemBufferGetDataPtr(const nanoem_buffer_t *buffer);` / `void nanoemBufferDestroy(nanoem_buffer_t *buffer);` | nanoem.h:755 / 771 / 863 | — |

格式判定：`nanoemModelGetFormatType` → `-1 NANOEM_MODEL_FORMAT_TYPE_UNKNOWN / 0 PMD_1_0 / 1 PMX_2_0 / 2 PMX_2_1`（枚举定义 `nanoem/nanoem.h:896-903`，实现 `nanoem/nanoem.c:4882`；实测 `test.pmx` 返回 1，我构造的 2.1 文件返回 2）。`nanoemModelGetCodecType` 返回 2 = UTF16（nanoem.h:4900-4914）。

### 5.2 VMD 读取

| 函数 | 头文件位置 | 实现位置 |
|---|---|---|
| `nanoem_bool_t nanoemMotionLoadFromBufferVMD(nanoem_motion_t *motion, nanoem_buffer_t *buffer, nanoem_frame_index_t offset, nanoem_status_t *status);` | **nanoem/nanoem.h:3974-3975** | nanoem/nanoem.c:6671 |
| `nanoem_bool_t nanoemMotionLoadFromBuffer(nanoem_motion_t *motion, nanoem_buffer_t *buffer, nanoem_frame_index_t offset, nanoem_status_t *status);` | nanoem/nanoem.h:4006-4007 | **nanoem/nanoem.c:6705-6708**（实现即直接转发给 VMD；`nanoemMotionLoadFromBufferNMD` 不在核心 nanoem.c 里） |
| `nanoem_motion_t *nanoemMotionCreate(nanoem_unicode_string_factory_t *factory, nanoem_status_t *status);` | nanoem/nanoem.h:3962-3963 | — |
| `void nanoemMotionDestroy(nanoem_motion_t *motion);` | nanoem/nanoem.h:4398 | — |

### 5.3 PMX 写出（只有 mutable 扩展有）

| 函数 | 头文件位置 | 实现位置 |
|---|---|---|
| `nanoem_bool_t nanoemMutableModelSaveToBuffer(nanoem_mutable_model_t *model, nanoem_mutable_buffer_t *buffer, nanoem_status_t *status);` | **nanoem/ext/mutable.h:4860-4861** | nanoem/ext/mutable.c:8804（PMX/PMD 分流 → mutable.c:8742 `nanoemMutableModelSaveToBufferPMX` / 8701 `...PMD`） |
| `nanoem_mutable_model_t *nanoemMutableModelCreate(nanoem_unicode_string_factory_t *factory, nanoem_status_t *status);` | nanoem/ext/mutable.h:4557-4558 | — |
| `nanoem_mutable_model_t *nanoemMutableModelCreateAsReference(nanoem_model_t *model, nanoem_status_t *status);` | nanoem/ext/mutable.h:4566-4567 | — |
| `nanoem_mutable_buffer_t *nanoemMutableBufferCreate(nanoem_status_t *status);` | nanoem/ext/mutable.h:29-30 | — |
| `nanoem_buffer_t *nanoemMutableBufferCreateBufferObject(nanoem_mutable_buffer_t *buffer, nanoem_status_t *status);` | nanoem/ext/mutable.h:108-109 | — |
| `void nanoemMutableModelDestroy(nanoem_mutable_model_t *model);` | nanoem/ext/mutable.h:4876-4877 | — |
| 逐对象写：`nanoemMutableModelVertexSaveToBuffer`(mutable.h:1696)、`...Material...`(1993)、`...Bone...`(2302)、`...Constraint...`(2421)、`...ConstraintJoint...`(2518)、`...Texture...`(2590)、`...MorphBone...`(2675)、`...MorphFlip...`(**2752**)、`...MorphGroup...`(2829)、`...MorphImpulse...`(**2926**)、`...MorphMaterial...`(3109)、`...MorphUV...`(3187)、`...MorphVertex...`(3265)、`...ModelMorph...`(3506)、`...Label...`(3588)、`...RigidBody...`(3854)、`...Joint...`(4034)、`...SoftBody...`(**4472**) | ext/mutable.h | ext/mutable.c |

### 5.4 VMD 写出

| 函数 | 头文件位置 | 实现位置 |
|---|---|---|
| `nanoem_bool_t nanoemMutableMotionSaveToBuffer(nanoem_mutable_motion_t *motion, nanoem_mutable_buffer_t *buffer, nanoem_status_t *status);` | **nanoem/ext/mutable.h:1494** | nanoem/ext/mutable.c:2862 |
| `nanoem_mutable_motion_t *nanoemMutableMotionCreateAsReference(nanoem_motion_t *motion, nanoem_status_t *status);` | nanoem/ext/mutable.h:1291-1292 | — |
| `nanoemMutableMotionSaveToBufferNMD(...)`（NMD only） | nanoem/ext/motion.h:53-54 | ext/motion.c |

### 5.5 API 疣（会影响我们接线的三处）

1. **Win32 unicode factory 入口没有公开声明**：`nanoemUnicodeStringFactoryCreateEXT` 在 `nanoem/ext/mbwc.c:344` 有实现，但**任何随库发布的头文件都没声明它**（`nanoem/ext/mbwc.h:13-14` 只声明 `nanoemUnicodeStringFactoryCreateMBWC`；只有 `nanoem/fuzz/common.h`、`nanoem/test/common.h`、`emapp/include/emapp/private/CommonInclude.h:128` 声明了 EXT 版本）。**消费者必须自己 `extern` 声明**，或者改用 `...CreateMBWC`。我的 harness 就是自己声明的。
2. 静态构建无 install 规则（见 4.2）。
3. `nanoemBufferCreate` **不拷贝**数据（nanoem.h:740 注释：`data must not be freed until nanoemBufferDestroy is called`），调用方要管生命周期。

### 5.6 PMX 2.1 的软体 / Flip / Impulse 变形字段怎么表达

**认，而且有专门的结构体和 getter。**

| 概念 | 结构体 / getter | 位置 |
|---|---|---|
| Flip 形态（翻转） | `struct nanoem_model_morph_flip_t { nanoem_model_object_t base; int morph_index; nanoem_f32_t weight; };` | **nanoem/nanoem_p.h:483-487** |
| | `nanoemModelMorphGetAllFlipMorphObjects(const nanoem_model_morph_t *morph, nanoem_rsize_t *num_objects);` | **nanoem/nanoem.h:2097** |
| | 写出：`nanoemMutableModelMorphFlipSaveToBuffer` | nanoem/ext/mutable.h:2752 |
| Impulse 形态（刚体脉冲） | `struct nanoem_model_morph_impulse_t { nanoem_model_object_t base; int rigid_body_index; nanoem_bool_t is_local; nanoem_f128_t velocity; nanoem_f128_t torque; };` | **nanoem/nanoem_p.h:489-495** |
| | `nanoemModelMorphGetAllImpulseMorphObjects(...)` | **nanoem/nanoem.h:2119** |
| | 写出：`nanoemMutableModelMorphImpulseSaveToBuffer` | nanoem/ext/mutable.h:2926 |
| 形态总入口 | `nanoemModelGetAllMorphObjects(const nanoem_model_t *model, nanoem_rsize_t *num_morphs);` | nanoem/nanoem.h:3139 |
| 其它 6 类形态 | `GetAllBoneMorphObjects`(2075-2086 区)/`GroupMorph`(2108)/`MaterialMorph`(2130)/`UVMorph`(2141)/`VertexMorph`(2152) | nanoem/nanoem.h |
| 软体 | `nanoemModelGetAllSoftBodyObjects(const nanoem_model_t *model, nanoem_rsize_t *num_soft_bodies);` | **nanoem/nanoem.h:3175** |
| 软体 anchor / pin | `nanoemModelSoftBodyGetAllAnchorObjects(const nanoem_model_soft_body_t *, nanoem_rsize_t *);` / `nanoemModelSoftBodyGetAllPinnedVertexIndices(const nanoem_model_soft_body_t *, nanoem_rsize_t *);` | nanoem/nanoem.h:2605 / 2614 |
| 软体逐字段 getter/setter | **约 40 个**：`nanoemModelSoftBodyGetShapeType`、`GetAeroModel`、`GetTotalMass`、`GetVelocitySolverIterations` … `nanoemModelSoftBodyIsClustersEnabled` | nanoem/nanoem.h:2560-2800 区 / nanoem.c:3144-3253 读 / nanoem.c:4720-4800 getter |

PMX 2.1 软体在 nanoem 里的二进制布局（和我们的解析严格对齐）：**18 个 float 配置**（VCF/DP/DC/LC/PR/VC/DF/MT/CHR/KHR/SHR/AHR + SoftVS{Rigid,Kinetic,Soft}Hardness + SoftVS{...}ImpulseSplit）→ **4 个 int**（velocity/positions/drift/cluster solver iterations）→ **3 个 float**（linear/angular/volume stiffness）→ anchor 列表 → pinned vertex 列表。读侧见 nanoem.c:3194-3248，写侧见 mutable.c:7658-7702。
（我在构造测试样本时先写成 12 个 float，结果 `status=4 NANOEM_STATUS_ERROR_NULL_OBJECT`；改成 18 个后正常 —— 这反证了上面这个布局是对的。）

### 5.7 ★ 未识别/未知字段是否被保留？——实测证据（这是本报告最重要的一节）

#### 结论先行

| 情形 | 是否保留 | 证据 |
|---|---|---|
| 标准 PMX 2.0 真实资产往返 | **逐字节相同** | recon: test.pmx 9631 B → 9631 B，`differing bytes=0` |
| 未用/未知 **bit**（骨骼 flags bit14 等） | **保留** | 读 raw u16（nanoem.c:1855）/ 写 raw u16（mutable.c:4323）；recon3 v4 全文件仅 1 字节不同 |
| 未用/未知 **尾随字节** | **静默丢弃，不报错** | recon: 9631+1 → load=1 status=0；recon3 v4: +3 字节 → 输出少 3 字节 |
| 头部 **非最小 index size** | **被规范化重算**，非逐字节 | mutable.c:8750-8755 + mutable_p.h:402/416；recon3 v0: bone_index_size 4→1，241→235 B |
| `info_length != 8` | **load 报成功但模型为空**（静默全量丢失） | nanoem.c:4843-4857；recon3 v2: 235 B → 69 B 空模型，status=0 |
| 材质 draw flag 的保留位 | **point-draw 位会清掉 bit1/2/3** | nanoem.c:1682-1689 读时改；recon3 v4: 0x5F → 0x51 |
| 块内**未知枚举值** | **硬失败**（不是保留） | 球面 mode=5 → load=0 status=103 MODEL_MATERIAL_CORRUPTED（recon3 v3） |
| VMD 插值 48 字节填充 | **写回全 0** | mutable.c:540-547；recon: 48 字节差异 |
| **PMX 2.1 软体 anchor** | **写坏（自身输出无法正确读回）** | recon6（见下），根因 mutable.c:7692 vs nanoem.c:3228 |
| **未识别块原样旁路通道** | **不存在** | API 里没有 raw chunk / opaque blob / 原始字节访问器；写入恒为「从解析后的对象模型重新序列化」 |

#### (a) 好的一面 —— 真实资产 PMX 往返逐字节相同

`.dsh\vendor\logs\recon.log`：

```
PMX input size=9631
nanoemModelLoadFromBufferPMX -> 1, status=0
  format=1 codec=2 additionalUV=0
  vertices=0
  materials=1
  bones=140
  morphs=30
  rigidBodies=0
  labels=9
nanoemMutableModelSaveToBuffer -> 1, status=0
[PMX round-trip] original=9631 bytes, re-serialized=9631 bytes, differing bytes in common prefix=0, first diff offset=-1
```

（`vertices=0` 是 `nanoemModelGetAllVertexObjects` 对 test.pmx 的返回值；test.pmx 是 emapp 的单测固件，几何量为 0。骨骼 140 个 → `nanoemModelGetObjectIndexSize(140)=2`，正好和原文件声明的 `bone_index_size=2` 一致，所以逐字节相同。）

recon3 v4（我手工构造的合法最小 PMX + 3 字节尾随垃圾 `de ad be`）：

```
=== v4 valid PMX + 3 trailing bytes de ad be (in=238) ===
load -> 1 status=0
parsed: vertices=1 materials=1 bones=1
re-serialized=235 bytes, differing=1, first diff=142
```

**关键读数**：在 235 字节公共前缀里**只有 1 个字节不同**（offset 142 = 材质 draw flag，0x5F→0x51），其余全部逐字节相同 —— 包括位 14 被置位的骨骼 flags `0x4002`（→ 证明「未识别/保留 bit 原样保留」）；而 3 个尾随字节被丢弃。

#### (b) 硬伤 —— PMX 2.1 软体写出是坏的

`.dsh\vendor\logs\recon6.log`（样本 `out/sb2-in.pmx`，我按 PMX 2.1 规范手工构造：300 顶点 → `vertex_index_size=2`；1 刚体 → `rigid_body_index_size=1`；1 软体 + 1 anchor(rigid=0, vertex=7, near=1) + 1 pinned vertex=9）：

```
crafted PMX 2.1 soft body input: 11783 bytes, vertices=300 vis=2 rbis=1, anchor vertex index=7, pinned=9
load crafted input: load=1 status=0
  vertices=300 softBodies=1
  anchors=1 pinnedVertexIndices=1
  pinned[0]=9                                  <-- 读侧完全正确
re-serialized=11782 bytes (input 11783), diffbytes=4 firstdiff=11775   <-- 少 1 字节
re-load nanoem's OWN output: load=1 status=0
  vertices=300 softBodies=1
  anchors=1 pinnedVertexIndices=0              <-- 静默损坏，status 仍是 0（成功）
```

**根因（源码级不对称）：**

| 位置 | 代码 |
|---|---|
| 读（**正确**，用 vertex_index_size） | `nanoem/nanoem.c:3228` `anchor->vertex_index = nanoemBufferReadIntegerNullable(buffer, vertex_index_size, status);` |
| 写（**错误**，误用 rigid_body_index_size） | `nanoem/ext/mutable.c:7691-7692`：`nanoemMutableBufferWriteInteger(buffer, anchor->rigid_body_index, rigid_body_index_size, status);` / `nanoemMutableBufferWriteInteger(buffer, anchor->vertex_index, rigid_body_index_size, status);` |
| 对照：pinned vertex 写对了 | `nanoem/ext/mutable.c:7700` 用 `vertex_index_size` |

**影响面极大**：软体模型的典型形态正是「顶点数千个（vertex_index_size=2）+ 刚体几十个（rigid_body_index_size=1）」，即**几乎每一个真·PMX 2.1 软体模型用 nanoem 写出后都会损坏**，而且因为 parse 返回值被丢弃（下条），重新读入时报「成功」，问题会静默流到下游。→ 这是我们必须在写侧自研（或至少自己写软体段）的核心理由。

#### (c) 未识别数据「不保留 / 不报错」的其余证据

**C1 尾随未知字节静默丢弃 + parse 返回值被丢弃**

`nanoem/nanoem.c:4856`（PMX 加载主函数）：
```c
nanoemModelParsePMX(model, buffer, status);      // 4856: 返回值被丢弃
...
return !nanoem_status_ptr_has_error(status);      // 4862
```
而 `nanoemModelParsePMX` 自身以 `return nanoemBufferIsEnd(buffer);` 结尾（`nanoem.c:1452`），专门用来检测「有多余/未识别数据」—— 但**这个返回值没人看**，于是检查彻底失效。
实测（recon / recon3 v4）：追加 1 或 3 个字节 → `load=1 status=0`，重存时字节被丢掉，**既不报错也不保留**。

**C2 头部 index size 被重算（非逐字节保真）**

`nanoem/ext/mutable.c:8749-8755`：
```c
origin->info_length = 8;
origin->info.vertex_index_size     = nanoemModelGetVertexIndexSize(origin->num_vertices);
origin->info.texture_index_size    = nanoemModelGetObjectIndexSize(origin->num_textures);
origin->info.material_index_size   = nanoemModelGetObjectIndexSize(origin->num_materials);
origin->info.bone_index_size       = nanoemModelGetObjectIndexSize(origin->num_bones);
origin->info.morph_index_size      = nanoemModelGetObjectIndexSize(origin->num_morphs);
origin->info.rigid_body_index_size = nanoemModelGetObjectIndexSize(origin->num_rigid_bodies);
```
规则（`nanoem/ext/mutable_p.h:401-427`）：顶点 index `≤0xff→1, ≤0xffff→2, else 4`；其它 index `≤0x7f→1, ≤0x7fff→2, else 4`。
实测 recon3 v0（合法但声明 `bone_index_size=4`）：
```
=== v0 bone_index_size=4 ... (in=241) ===
load -> 1 status=0   parsed: vertices=1 materials=1 bones=1
material draw flag byte @145 in=0x5f
bone flags u16 @211 in=0x4002
re-serialized=235 bytes, differing=39, first diff=14
out header index sizes [11..16]: 01 01 01 01 01 01
```
语义等价（索引值本身不重排、顺序不变），但**不逐字节保真**。这对我们「未识别字段原样保留、不重排序」的要求是一个明确的不满足项 —— **对象顺序确实不重排**（写入顺序恒为 vertices→surface→textures→materials→bones→morphs→labels→rigidbodies→joints→softbodies，`mutable.c:8771-8786`；骨骼另有一份按物理次序排序的 `ordered_bones` 私有数组，但 `model->bones` 保持原序，`nanoem.c:1273-1277`），但**头部与填充字节会被改写**。

**C3 `info_length != 8` → 静默空模型**

`nanoem/nanoem.c:4842-4857`：`model->info_length = readByte()`，**只有等于 8 才继续解析**，否则直接跳到 4862 的 `return !has_error`，而 4840 已经把 status 置成 SUCCESS。
实测 recon3 v2（235 B、info_length=7）：
```
=== v2 info_length=7 (invalid) (in=235) ===
load -> 1 status=0
parsed: vertices=0 materials=0 bones=0
re-serialized=69 bytes, differing=4, first diff=8
```
**235 字节的真实模型 →「加载成功」→ 存成 69 字节的空模型。** 这是最危险的静默失败模式。

**C4 材质 draw flag 的保留位被改**

`nanoem/nanoem.c:1681-1689`：先 `material->u.value = readByte()`（整字节保留），但紧接着
```c
if (material->u.flags.is_point_draw_enabled) {          // bit6
    material->u.flags.is_casting_shadow_enabled = 0;    // bit1
    material->u.flags.is_casting_shadow_map_enabled = 0;// bit2
    material->u.flags.is_shadow_map_enabled = 0;        // bit3
} else if (material->u.flags.is_line_draw_enabled) {    // bit7
    material->u.flags.is_edge_enabled = 0;              // bit4
}
```
写侧是 raw byte（`mutable.c:3935` `nanoemMutableBufferWriteByte(buffer, origin->u.value, status);`）。实测 recon3 v4：`0x5F → 0x51`（唯一变化的那个字节）。bit 布局见 `nanoem_p.h:344-356`。

**C5 块内未知枚举值是硬失败、不是保留**

recon3 v3（球面 mode=5，非 0/1/2/0xff）：
```
=== v3 sphere mode=5 (invalid) (in=235) ===
load -> 0 status=103          <-- 103 = NANOEM_STATUS_ERROR_MODEL_MATERIAL_CORRUPTED
parsed: vertices=1 materials=0 bones=0
```
同样地，`nanoem/nanoem.c:2933-2935`（刚体 shape 非 0/1/2）、`2945-2955`（transform type 非 1/2/3）、`1537-1541`（顶点权重类型非 0..4）都是硬 error。
→ **未知值不会「原样保留」，而是让整个文件加载失败。**

**C6 非规范文件的静默错位（鲁棒性缺陷，与 C1 同源）**

recon2 variant 1（`logs/recon2.log`）我故意写了一个 toon flag 与 toon index 尺寸不匹配的文件（**注意：这是我构造的非规范文件**，PMX 规范规定 toon flag=1 时 toon value 是 1 字节内部索引）：
```
=== variant 1: crafted PMX ... (toon_flag=1) ===
nanoemModelLoadFromBufferPMX -> 1 status=0
  vertices=1 materials=1 bones=0        <-- 骨骼本该是 1，被静默吞掉
re-serialized=208 bytes (input 252)
```
**load 报成功、模型静默截断、写回 208 字节。** 结合 C1 的「parse 返回值被丢弃」，这说明 nanoem 对「长度/索引不一致的语料」不具备失败保护 —— 对我们要做批量资产导入是不可接受的。
（顺带核实：nanoem 的 toon flag 语义**是正确的**，与公开规范一致 —— `toon flag=1 → 1 字节内部索引`，见 `nanoem.c:1710-1716` 与写侧 `mutable.c:3943-3944`。公开规范出处：[OpenMMD PMX 2.1 specification](https://github.com/dskjal/OpenMMD/blob/main/docs/specification/pmx2.1-specification.md)：「Toon reference: 0 = Texture reference, 1 = internal reference / Toon value will be a texture index unless the Toon reference byte is equal to 1, in which case Toon value will be a byte」。）

#### (d) VMD 的保真度

`.dsh\vendor\logs\recon.log`（合成 VMD：1 个骨骼关键帧，16 个有效插值字节 = 01..10，48 个填充字节 = 0xAB）：

```
VMD synthetic size=185
nanoemMotionLoadFromBufferVMD -> 1, status=0
  nanoemMutableMotionSaveToBuffer -> 1, status=0
[VMD round-trip] original=185 bytes, re-serialized=185 bytes, differing bytes in common prefix=48, first diff offset=117
  orig  : 09 0a 0b 0c 0d 0e 0f 10 ab ab ab ... ab
  out   : 09 0a 0b 0c 0d 0e 0f 10 00 00 00 ... 00
```

- 16 个有效插值字节（X/Y/Z/R 四个通道各 4 个贝塞尔控制点，按列主序）**原样保留**，读 `nanoem.c:5720-5724`（+ 5725 `nanoemBufferSkip(buffer, 48, ...)`），写在 `mutable.c:540-544`。
- **48 个填充字节被写成 0**（`mutable.c:545-547`：`for (i = 0; i < 48; i++) nanoemMutableBufferWriteByte(buffer, 0, status);`）。VMD 规范里这 48 字节是未使用区，语义上无害，但**不是逐字节无损**。
- 相机关键帧同理（`mutable.c:575-581`）。
- VMD 关键帧的骨骼名是 15 字节定长 CP932（`mutable.c:530-536`），会被重新编码/截断 —— 对超长名或非法 CP932 名字有风险。
- **注意**：`nanoem_motion_bone_keyframe_t.stage_index` / `is_physics_simulation_enabled` 虽然存在（`nanoem.c:5660`），但 `nanoemMotionBoneKeyframeSaveToBuffer`（`mutable.c:517-549`）**完全没写这两个字段**；VMD 读入时也没设置 stage_index（`grep "->stage_index =" nanoem/nanoem.c` 只命中 `1853` 的 PMX 骨骼）。如果我们的管线依赖 VMD 的「物理演算後」标志，这里需要单独核实（本报告**无该标志的往返证据**）。

#### (e) 语义无损要求的总体裁决

我们的要求是「**未识别字段原样保留、不重排序**」。nanoem 的实际行为：

- ✅ **不重排序**（块顺序固定、对象数组保序、raw 位域如骨骼 flags 原样）。
- ⚠️ **识别字段的编码形式会改**：头部 index size 重算、VMD 填充清零、材质 flag 特例清位。
- ❌ **未识别字段既不保留也不报错**：尾随字节被静默丢弃（C1），`info_length≠8` 静默变空模型（C3），非规范长度错位静默截断（C6）。
- ❌ **没有任何 raw / opaque / 原始字节旁路通道**。
- ❌ **PMX 2.1 软体写出损坏**（5.7b）。

→ **若把 PMX/VMD 写出整个交给 nanoem，无法满足「语义无损」。** 要落地，必须（i）写侧自研，或（ii）在 nanoem 之外维护「原文件字节 + 差异补丁」，或（iii）对 nanoem 打补丁（违反「不改上游」约束）。

---

## 6. 结论与工程量估计

### 6.1 一句话结论

**可用 / 不可用 / 可用但代价是 X** → **「可用，但代价是写侧不能用」**：

- 可用面：`NANOEM_MINIMAL=ON + NANOEM_ENABLE_BULLET=OFF (+ 可选 NANOEM_ENABLE_NMD=OFF)` 一键 configure 成功；纯 C99 静态库 1.93–2.20 MiB；无 Qt/zlib/TBB 等外部依赖；MIT；PMX 2.0/2.1 + PMD + VMD 读侧实现正确、对真实资产逐字节兼容；软体/anchor/pinned/Flip/Impulse 在对象模型里都有表达。
- 不可用面：写侧（`ext/mutable.c`）**不满足语义无损**，且 **PMX 2.1 软体写出有确证的损坏 bug**（`mutable.c:7692` 用错 index size）；加载路径**丢弃 parse 返回值**（`nanoem.c:4856`），对畸形/未知数据静默成功。

### 6.2 对 ADR-0002 的具体建议（IO 部分需显式收窄）

1. **保留** ADR-0002 的「IO 层基于 nanoem 核心库」「NANOEM_MINIMAL，无 Qt」—— 这两条经实测成立（且无 zlib/TBB/nanomsg 负担）。
2. **新增约束**：「nanoem 仅用于**读**路径（PMX/PMD/VMD/NMD 解析 + 对象模型）；写出路径自研」。ADR 里应写明理由（软体写出 bug + 字段编码规范化 + 无 raw 旁路）。
3. **新增要求**：读入时必须自己夹一层校验 —— 因为 nanoem 会静默成功。至少要做：`info_length==8` 检查、`nanoemModelGetFormatType` 与期望一致、对象计数非零校验、`nanoemBufferGetOffset(buffer) == nanoemBufferGetLength(buffer)`（**自己检查是否消费完整个文件**，用来弥补 `nanoem.c:4856` 丢弃返回值的缺陷）。
4. **新增保留**：为「未识别字段原样保留」一定要保留原始文件字节，并在我们自己的写出端做「已知字段覆盖 + 未识别块字节原样搬运」，或者在写出端拒绝输出（明确报错）而不是静默降级。
5. 许可证边界：只 vendor `nanoem/`（+ `nanoem/ext/`），**不要 vendor `emapp/`**，以保持 MIT。
6. 工程接入：优先 `add_subdirectory` + `-DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF`；注意静态构建**没有 install 规则**，以及 `nanoemUnicodeStringFactoryCreateEXT` **没有公开声明**（需自己 extern 或改用 `...CreateMBWC`）。

### 6.3 「把 IO 交给 nanoem，我们自己的场景模型转换层要写多少」

| 模块 | 估算 LOC | 说明 |
|---|---|---|
| PMX → 我们的场景模型（读侧转换） | **1,200 – 2,000** | 顶点（BDEF1/2/4/SDEF/QDEF + 附加 UV）、材质、骨骼（含 IK/固定轴/局部轴/外部亲/继承）、7 类形态（含 Flip/Impulse）、显示枠、刚体、关节、软体（含 anchor/pin）。约 40 个 getter 家族 |
| VMD → 我们的动作模型（读侧转换） | **400 – 700** | 6 种关键帧（骨骼/形态/相机/灯光/自阴影/显示）、64 字节插值 → 4 通道贝塞尔、CP932 骨骼名映射、帧偏移 |
| PMD（可选兼容） | 200 – 400 | 若需要旧格式 |
| **写出端自研（PMX + VMD）** | **1,500 – 2,500** | 含 index size 最小编码、块顺序固定、软体段正确（绕开 `mutable.c:7692` 的 bug）、VMD 填充字节策略 |
| 「未知块原字节旁路」（无损通道） | **300 – 500** | 原始字节保留 + 已知字段覆盖 + 未识别区段搬运 |
| nanoem 静默失败防御层 | 150 – 300 | 见 6.2 第 3 条 |
| **合计** | **≈ 3,800 – 6,400 LOC** | 对比：完全自研读+写（含 PMX 2.0/2.1 + PMD + VMD 二进制解析、形态、软体、IK、CP932/UTF16 转换）保守估计 **6,000 – 10,000 LOC**，且要自己踩全部规范坑 |

→ **接 nanoem 读侧大约省一半到 2/3 的工作量，同时把「读得对不对」的风险外包给一个 8 年历史、有单测+fuzz（`nanoem/test/` 22 个 `*_keyframe.cc`、`nanoem/fuzz/` 5 个 libFuzzer 目标）的实现。**

---

## 附录 A：复现步骤（全部在 `.dsh\vendor` 内）

```bat
:: 1) clone
cd /d D:\Koracan\source\cpp\mikumikudream\.dsh\vendor
git clone --recurse-submodules https://github.com/hkrn/nanoem.git nanoem

:: 2) 构建核心库（成功）
cmd /c attempt2.bat        :: -> build-attempt2/nanoem/nanoem.lib (2,304,842 B)
cmd /c attempt3.bat        :: NMD=OFF -> build-attempt3/nanoem/nanoem.lib (2,022,702 B)

:: 3) 侦察 harness（自己 extern 声明 nanoemUnicodeStringFactoryCreateEXT）
cmd /c harness\build.bat   :: recon.exe  - test.pmx 往返 + 合成 VMD 往返
cmd /c harness\build2.bat  :: recon2.exe - crafted PMX（含非规范 toon 变体）
cmd /c harness\build3.bat  :: recon3.exe - v0..v4 定点探针（index size / info_length / 未知枚举 / 尾随字节）
cmd /c harness\build4.bat  :: recon4.exe - PMX 2.1 软体（早期版本，布局调试用）
cmd /c harness\build5.bat  :: recon5.exe - 软体布局二分定位
cmd /c harness\build6.bat  :: recon6.exe - ★ 软体 anchor index-size 不对称的判定性实验
```

## 附录 B：本报告新增/变动的文件清单（全部在 `.dsh\vendor` 内，均为 gitignore 区）

- `.dsh\vendor\nanoem`（clone 的仓库，commit `30acffa`）
- `.dsh\vendor\build-attempt1|build-attempt2|build-attempt3`（构建树）
- `.dsh\vendor\attempt1.bat`、`attempt2.bat`、`attempt3.bat`
- `.dsh\vendor\step0-toolchain.bat`
- `.dsh\vendor\logs`（`attempt{1,2,3}.log`、`recon{,2,3,4,5,6}.log`、`version.c.txt`）
- `.dsh\vendor\harness`（`recon{,2,3,4,5,6}.c`、`build{,2,3,4,5,6}.bat`、`*.exe`、`out/`）
- `.dsh\vendor\out`（crafted 样本与往返结果：`test-roundtrip.pmx`、`in-synthetic.vmd`、`out-synthetic.vmd`、`crafted-*.pmx`、`v0..v4.pmx`、`sb2-in.pmx`、`sb2-out.pmx`）
- 本报告 `.dsh\vendor\nanoem-recon.md`

**未改动 `D:\Koracan\source\cpp\mikumikudream` 下任何已跟踪文件，未执行任何 git 提交，未修改 nanoem 上游源码。**

（收尾时的 `git status --porcelain` 输出，仅供交叉核对：` M docs/adr/0002-absorb-saba-source.md`、`?? .scratch/cli-bake-pipeline/plan.md`、`?? .scratch/cli-bake-pipeline/recon/` —— **这三项都不是本次侦察产生的**，本次报告与产物全部在 gitignore 的 `.dsh/` 下（`git check-ignore -v .dsh/vendor/nanoem-recon.md` → `.gitignore:1:.dsh`）。）

## 附录 C：本次侦察中「有疑问但未取得硬证据」的点

1. **刚体 transform type 的取值域**：nanoem 只接受 1/2/3（`nanoem.c:2945-2955`），而部分公开文档写 PMX 用 0/1/2。我没能找到带刚体且 mode=0 的真实 PMX 来实测（`emapp/test/fixtures/test.pmx` 的 `rigidBodies=0`）。**建议在票 03 里用真实带物理的 PMX 验证一次**，这会影响「真实资产能否加载」。
2. **VMD 的「物理演算後」标志**：`stage_index` / `is_physics_simulation_enabled` 在 VMD 写侧没有落盘代码（`mutable.c:517-549`），读侧也没赋值。我**没有**对此做往返实测，不确定 MMD 把它存在哪里、以及 nanoem 是否丢失它。
3. `nanoemModelGetAllVertexObjects` 对 `test.pmx` 返回 0 —— test.pmx 是 emapp 的单测固件（无几何），不是 nanoem 的读侧缺陷；但我**没有**用真实带几何的 PMX 做过大文件（数万顶点）的往返与性能测试。
