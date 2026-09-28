# vendored Alembic 1.8.12（ABC / Ogawa 写出与读回）

票 07（ABC 导出）自带这个第三方库：**用官方 SDK，不自研书写器**（决策与证据见
`.scratch/cli-bake-pipeline/plan.md` §11 与 `.scratch/cli-bake-pipeline/recon/abc-recon.md`）。

| 项 | 值 |
|---|---|
| 上游 | https://github.com/alembic/alembic |
| tag | `1.8.12` |
| commit | `6f59e4d0c9012c67e242da510b31d96504db8e01`（2026-07-01） |
| 源码 | `lib/Alembic/**`（103 个 .cpp / 154 个 .h）+ 根 `CMakeLists.txt` + `lib/**/CMakeLists.txt` |
| 许可 | **BSD-3-Clause**（不是 MPL-2.0），见 `LICENSE.txt`；附加条款见 `THIRD-PARTY.txt` |
| 校验 | `tools/verify_alembic_vendor.py`（逐字节 + sha256，275 个文件） |
| manifest sha256 | `1071653cd733dc421a18780b82b41a67dd812ddc129819bd7d4015614ecee33a` |

## 复制了什么 / 排除了什么

复制（逐字节等于该 tag 的 blob）：

- `CMakeLists.txt`、`LICENSE.txt`、`THIRD-PARTY.txt`
- `lib/CMakeLists.txt`、`lib/Alembic/CMakeLists.txt`、`lib/Alembic/AlembicConfig.cmake.in`
- `lib/Alembic/{Util,AbcCoreAbstract,AbcCoreOgawa,Abc,AbcCoreFactory,AbcCoreLayer,AbcGeom,AbcCollection,AbcMaterial,Ogawa}`

刻意排除（要么用不到，要么是别的许可证/别的构建系统）：

- 每个子目录下的 `Tests/`（`USE_TESTS=OFF` 时不会被 add_subdirectory）
- `lib/python`（PyAlembic）、`python/`、`arnold/`、`maya/`、`prman/`、`houdini/`、`bin/`、`examples/`
- `lib/Alembic/AbcCoreHDF5`（只有 `USE_HDF5=ON` 才编；Ogawa 是内建后端，静态链接不需要 HDF5/zlib）
- `cmake/`（里面 5 个 `.cmake` 全是上面那些被关掉的特性在用；根 CMakeLists 只 include 被 gate 住的那几个）
- `setup.py` / `NEWS.txt` / `FEEDBACK.txt` / `README.txt` / `ACKNOWLEDGEMENTS.txt`（与构建无关）

## 怎么复现这份 vendoring

源 clone 在 `D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/alembic`（recon 留下的）。
**必须用 `git archive` 取 tag 的字节，不能用那个工作树**（它的 HEAD 是 master 的 `2d54c7c`，比 1.8.12 多 2 个提交）：

```bash
git -C <clone> -c core.autocrlf=false archive --format=tar 1.8.12 -- \
    CMakeLists.txt LICENSE.txt THIRD-PARTY.txt lib/CMakeLists.txt \
    lib/Alembic/CMakeLists.txt lib/Alembic/AlembicConfig.cmake.in \
    lib/Alembic/{Util,AbcCoreAbstract,AbcCoreOgawa,Abc,AbcCoreFactory,AbcCoreLayer,AbcGeom,AbcCollection,AbcMaterial,Ogawa} \
  | tar -x -C third_party/alembic
# 然后删掉 **/Tests/**（上面的路径里带了 Tests 子目录）
```

两处坑（票 01 在这里翻过车）：

1. `core.autocrlf=true` 时**裸的 `git archive` 会把 LF 变成 CRLF**（实测 `lib/Alembic/Util/Murmur3.cpp`：
   raw blob 8898 B → archive 9166 B）。所以本目录的 `.gitattributes` 写着 `* -text`，
   且 `tools/verify_alembic_vendor.py` 用 `git -c core.autocrlf=false archive` 做参考、并逐成员再对一次
   `git cat-file blob`。少了这一步，「逐字节一致」就是假绿。
2. 逐字节证明要在**从版本库 checkout 出来的树**里跑（plan §7）：
   `git worktree add --detach <临时绝对路径> <sha>` 然后在那里跑同一个脚本。

## CMake 开关（照抄 recon §2.2 的实测配方）

vendoring 的 `CMakeLists.txt` **一个字都没改**，开关全部在 `src/export/CMakeLists.txt` 里以普通变量
在 `add_subdirectory` 之前设好（alembic 的 `CMAKE_MINIMUM_REQUIRED(3.29)` 让 CMP0077 是 NEW，
子目录里的 `option()` 不会覆盖父作用域的值）：

```
USE_ARNOLD=OFF USE_BINARIES=OFF USE_EXAMPLES=OFF USE_HDF5=OFF
USE_MAYA=OFF USE_PRMAN=OFF USE_PYALEMBIC=OFF USE_TESTS=OFF
ALEMBIC_BUILD_LIBS=ON ALEMBIC_SHARED_LIBS=OFF
QUIET=ON                      # 否则它会 SET(CMAKE_VERBOSE_MAKEFILE TRUE)
```

接进来时踩到的两件事（都写在 `src/export/CMakeLists.txt` 的注释里）：

- **Imath 必须 `IMATH_INSTALL=ON`（默认值）**：Alembic 的 `install(EXPORT AlembicTargets)` 与
  `export(TARGETS Alembic)` 要求链接目标也在某个 export set 里，否则 configure 直接报
  `export called with target "Alembic" which requires target "Imath" that is not in any export set`。
  我们从没跑过 `cmake --install`，这些规则只是让 configure 过得去。
- **Imath 必须是静态**（`BUILD_SHARED_LIBS=OFF`）：Imath 自己的 `config/ImathSetup.cmake` 里
  `option(BUILD_SHARED_LIBS ... ON)`，动态构建会带 `IMATH_DLL` 与运行时要找的 `Imath-3_2.dll`。
- 运行时库 **`MultiThreadedDLL`**：`add_subdirectory` 之后对 `Alembic` 与 `Imath` 两个 target 强制
  `set_property(TARGET ... PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`（plan §4.2）。
  证据：`mmdm.exe` 链接时**没有任何 LNK2038**。

构建成本（recon 实测，本仓库同量级）：104 个编译单元 / 墙钟 ~29 s / `Alembic.lib` ~39 MB。

## 许可与 THIRD_PARTY_NOTICES（ADR-0005：MIT 发布 + 分发二进制）

Alembic 全程（2009 首个公开版 → 1.8.12）都是 **3-clause BSD**，SPDX 行是 1.8.10 才补的；
全仓库 grep 不到任何 MPL 文本。BSD-3 允许静态链接进 MIT 产物，只要求二进制分发时随文档复制
版权声明、条款与免责声明。`THIRD_PARTY_NOTICES` 需要放这两段原文：

1. `third_party/alembic/LICENSE.txt` **全文**（36 行，含 SPDX 行与 `TM & (c) 2009-2015 Lucasfilm
   Entertainment Company Ltd.` 版权行 + 三条条款 + 免责声明）。
2. `third_party/alembic/THIRD-PARTY.txt` 里的 **`ALEMBIC ATTACHMENT A — REQUIRED NOTICES FOR
   DISTRIBUTION`（ILM 免责声明）那一整段**。同文件里的 Boost 声明可以照抄也可以注明"仓库里没有
   Boost 代码"——上游自己写着这句话。

条款 3 的要求：不要声称 ILM/Sony 背书。

## 参考源的再生成（票 02 追加）

两个参考 clone（Alembic `1.8.12`、Imath `v3.2.1`）**不进 git**，走 `tools/vendor_refs.py` 的定位规则；
取回时**连 tag→commit 一起核**（tag 被别人挪了、或拿到别的 revision ⇒ 当场红）：

```bat
cmd //c "tools\fetch_vendor_refs.bat"                    rem 三个参考源一起取
<python> tools\verify_alembic_vendor.py --fetch          rem 只取这两个 tag
<python> tools\verify_alembic_vendor.py --fetch --only imath
```

逐字节比对的执行者在测试流程里：`tests/test_02_vendor_verify.py`（275 个文件；
manifest sha256 `1071653cd733dc421a18780b82b41a67dd812ddc129819bd7d4015614ecee33a`）。
参考源不在盘上时按票 01 的 skip 契约 skip（理由带取回命令与找过的所有候选路径）。
细节见 `docs/build/vendor-refs.md`。
