# vendored Imath 3.2.1（Alembic 唯一的硬依赖）

票 07（ABC 导出）自带这个第三方库：Alembic 的公共头直接 `#include <Imath/...>` 并且
`TARGET_LINK_LIBRARIES(Alembic LINK_PUBLIC Imath::Imath)`，**没有任何可以关掉的开关**
（任务清单里那个 `ALEMBIC_USE_IMATH` 在全仓库 grep 零命中，见 recon §1.3）。

| 项 | 值 |
|---|---|
| 上游 | https://github.com/AcademySoftwareFoundation/Imath |
| tag | `v3.2.1` |
| commit | `fbcfb9833fe78277299080e8700fcf749a468bb0` |
| 源码 | 根 `CMakeLists.txt` + `config/` + `cmake/` + `src/Imath/**`（6 个 .cpp / 41 个 .h） |
| 许可 | **BSD-3-Clause**（Copyright Contributors to the OpenEXR Project），见 `LICENSE.md` |
| 校验 | `tools/verify_alembic_vendor.py`（逐字节 + sha256，56 个文件） |
| manifest sha256 | `b6f8f4f635bc01965a6cd48407a01a44c901ff48d2c2984a5a46ad03996769df` |

## 复制了什么 / 排除了什么

复制（逐字节等于该 tag 的 blob）：`CMakeLists.txt`、`LICENSE.md`、`config/`、`cmake/`、`src/Imath/`。

刻意排除：

- `src/ImathTest`（测试；`IMATH_IS_SUBPROJECT` 为真时本来也不会 add_subdirectory）
- `src/python`（PyImath / boost）、`src/pybind11`（PyImath / pybind11）
- `website/`、`share/ci/**`（CI 清单与脚本）、`.github/`
- 上游 `README.md`：本目录的 `README.md` 是我们自己写的 vendoring 说明（同名路径，二者只能留一个）
- `cmake/` 与 `config/` 是**整目录**收进来的（一共 12 个小文件）—— 它们是 configure 阶段的
  `include()` 目标（`config/ImathSetup.cmake` 等），漏一个就 configure 不过；体积可忽略。

## 怎么复现

源 clone 在 `D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/imath`：

```bash
git -C <clone> -c core.autocrlf=false archive --format=tar v3.2.1 -- \
    CMakeLists.txt LICENSE.md config cmake src/Imath \
  | tar -x -C third_party/imath
```

`.gitattributes`（`* -text`）与「逐字节证明要在 checkout 出来的树里做」的理由与
`third_party/alembic/README.md` 完全一样，见那里。

## 构建方式与三个必须的覆盖

Imath 由 `src/export/CMakeLists.txt` 用 `add_subdirectory` 接进来（不是 `find_package` ——
静态构建没有 install 前缀可用），并且**必须**显式覆盖三件事：

1. `BUILD_SHARED_LIBS=OFF`：Imath 的 `config/ImathSetup.cmake` 里是
   `option(BUILD_SHARED_LIBS "Build shared library" ON)`，不改会编出 `Imath-3_2.dll` 并且
   `IMATH_DLL` 会传染给 Alembic（recon §2.1 的配方就是 `-DBUILD_SHARED_LIBS=OFF`）。
2. `IMATH_INSTALL=ON`（默认值，别关）：Alembic 的 `export(TARGETS Alembic)` 要求 Imath 也在
   某个 export set 里，关掉就直接 configure 失败：
   `export called with target "Alembic" which requires target "Imath" that is not in any export set`。
3. 补一个 INTERFACE 头文件根：Alembic 的公共头按**安装布局**写 `#include <Imath/half.h>`
   （`lib/Alembic/Util/Foundation.h:45`），而 Imath 作为子项目只导出
   `$<BUILD_INTERFACE:.../src/Imath>`（供 `<ImathVec.h>` 用），所以
   `target_include_directories(Imath INTERFACE .../third_party/imath/src)` 是必需的，
   否则 Alembic 的 103 个编译单元全在 Foundation.h 上 C1083。

运行时库：`set_property(TARGET Imath PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`（plan §4.2）。

## 许可与 THIRD_PARTY_NOTICES（ADR-0005）

Imath = **BSD-3-Clause**，零 copyleft 风险，允许静态链接进 MIT 产物。
`THIRD_PARTY_NOTICES` 需要放 `third_party/imath/LICENSE.md` 的**全文**：

> Copyright Contributors to the OpenEXR Project. All rights reserved.
> （三条条款 + 免责声明，见本目录 `LICENSE.md`）

条款 3 的要求：不要用 OpenEXR/Imath 的名号背书。

## 参考源的再生成（票 02 追加）

参考 clone（tag `v3.2.1` → commit `fbcfb9833fe78277299080e8700fcf749a468bb0`）**不进 git**，
走 `tools/vendor_refs.py` 的定位规则；取回时就把 tag→commit 核过（不符当场红）：

```bat
cmd //c "tools\fetch_vendor_refs.bat"                    rem 三个参考源一起取
<python> tools\verify_alembic_vendor.py --fetch          rem 两个 tag 一起
<python> tools\verify_alembic_vendor.py --fetch --only imath
```

逐字节比对的执行者在测试流程里：`tests/test_02_vendor_verify.py`（56 个文件；
manifest sha256 `b6f8f4f635bc01965a6cd48407a01a44c901ff48d2c2984a5a46ad03996769df`）。
细节见 `docs/build/vendor-refs.md`。
