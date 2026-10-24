# 03 第三方兼容：vendored 树在 clang-cl 下编得过

**要建的**：按上一张票的清单，让全部目标在 `clang-cl` 下 0 error，同时今天的 `cl` 也仍然绿。
两处已知卡点：vendored Bullet 2.76 的一处窄化（一条只对该目标生效、且只在编译器是 clang 系时
给出的编译选项即清零），以及同一个库里三处一元负号的重载歧义（加显式 `static_cast<float>`，
语义零变化，与 vendor manifest 和校验脚本同一次提交）。`clang` 暴露出来的产品代码瑕疵
正经修掉，不加全局静音 define。

**Blocked by:** 02

**Status:** done（分支 clang-03-vendored-compat；基于 7594dc3f；读数见 Comments）

- [x] `clang-cl` 下全部目标 0 error（缓存关，便携构建配置也跑一次）。
- [x] 窄化选项只作用于 vendored Bullet 的目标；仓库级编译选项未变。
- [x] 三处一元负号的补丁是语义零变化的，vendor manifest 与校验脚本在同一次提交里更新，校验绿。
- [x] `cl` 上仍然全绿（补丁与选项都不改变 `cl` 编出来的东西）。
- [x] 产品代码的 warning 修掉且没有新增全局静音 define；third_party 的 warning 不动。

## Comments

**落地**（四个提交）

- `25420ab0` vendor：`third_party/bullet-2.76/src/BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp`
  三个一元负号写成 `-static_cast<float>(x.m_appliedImpulse)`（并加一行 zlib 条款 2 的"改动已明示"标记）；
  `third_party/bullet-2.76/CMakeLists.txt` 给 `bullet276` 一个 `-Wno-c++11-narrowing`，条件
  `CMAKE_CXX_COMPILER_ID MATCHES "Clang"`；`tools/verify_bullet_vendor.py` 加补丁表 `PATCHES`
  （相对路径 → 打完补丁后的 sha256 + 一行理由）；`third_party/bullet-2.76/README.md` 与
  `THIRD_PARTY_NOTICES` 的"逐字节一致"改成"逐字节一致，除一处登记在 `tools/verify_bullet_vendor.py` 的补丁"。
- `c9039460` src：`src/core/env.h` 的 `mmdm::environment`（Windows `_dupenv_s` → `thread_local`
  `std::string` → `c_str()`，其它平台 `std::getenv`），src/ 下 65 处 `std::getenv` 全部换成它；
  `src/core/file_ops.h` 加 `mmdm::errno_text`（Windows `strerror_s`）。
- `ff7953b4` src：`_wfopen`/`fopen` 走 `_wfopen_s`/`fopen_s`（非 Windows 分支保持 `fopen`），
  `manifest.cpp` 的 `strerror` 走 `errno_text`，`motion_edit.cpp` 的截断真的处理掉，
  `entry_commands.cpp` 的 `%d` 改 `%lld`，`viewport.cpp` 的 switch 点名那三个平面平移手柄。
- `docs`：本文件。

**读数**（本机 14 逻辑核；clang-cl 构建全部 `CMAKE_BUILD_PARALLEL_LEVEL=14`、无 vcvars）

1. **clang-cl 全目标 0 error。** 工具链：mise 的 clang 23.1.4、VS 18 的 `cl 14.51.36231`、
   Windows SDK 10.0.26100.0、CMake 4.3.1-msvc1、Ninja；环境只有 `VCToolsInstallDir` 与 `LIB`
   （`.dsh/clang03/env.py`，照 `clean_env.py` 的形状），没有 `INCLUDE`、没有 vcvars。
   编译器启动器留空（= 缓存关）。干净目录 `.dsh/build-clang`：configure rc=0（18.9 s），
   构建 498 条边 rc=0，**error 0 行**，**warning 9 行 / 7 处，全在 `third_party/nanoem`**
   （`strncpy`，按票面不动）；`src/` 的 warning 0 行 / 0 处。便携配置另起干净目录
   `.dsh/build-clang-portable`（`-DMMDM_PORTABLE_BUILD=ON`）：rc=0，error 0，warning 仍是
   9 行 / 7 处（同一批 nanoem）。
2. **`cl` 仍然全绿，且补丁不改变它编出来的东西。** `mise run build` rc=0（`[OK] …\build\mmdm.exe`）。
   同一棵树的同一构建目录、同一串 `cl` 命令行（从 `ninja -t commands` 抄下来，绕开 ccache），
   上游源码与补丁源码各编一次 `btSequentialImpulseConstraintSolver.cpp`：两个 `.obj` 都是 138336 B，
   **逐字节只有 1 个字节不同 —— COFF 头 offset 4 的 time-date stamp**；section 表、每个 section 的原始
   字节、符号表（1527 条）、字符串表全部相同。`btSerializer.cpp.obj` 补丁前后 sha256 相同
   （`42b6352b…`），因为那条选项对 `cl` 根本不出现（条件不成立，见第 3 格）。
3. **窄化选项只作用于 `bullet276`。** `.dsh/build-clang/build.ninja`：带 `-Wno-c++11-narrowing`
   的编译边 **115 条，全部属于 `third_party\bullet-2.76\`**（正好是 bullet276 的 115 个 `.cpp`），
   其余任何目标的 FLAGS 里 0 条；`CMakeFiles/rules.ninja` 里 0 条（不是规则模板的一部分）。
   两个构建目录的 `CMAKE_CXX_FLAGS` 都是 `/DWIN32 /D_WINDOWS /EHsc`，与改动前的 `cl` 构建同值
   （`build/CMakeCache.txt` 逐字相同）。`cl` 的 `build/build.ninja` 里这条选项出现 **0 次**，
   `bullet276` 在 `cl` 下的 FLAGS 与改动前一行不差。
   一条编译边的完整位置（`.dsh/build-clang/build.ninja`，bullet276 的 `btSerializer.cpp`）：
   `FLAGS = /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD /EHsc /O2 /W0 /DNDEBUG /DWIN32 /D_WINDOWS /D_CRT_SECURE_NO_WARNINGS -Wno-c++11-narrowing`
   （`/W0` 与 `_CRT_SECURE_NO_WARNINGS` 是 bullet276 早就有的 target 级选项，没有新增仓库级静音）。
4. **校验脚本绿，且表不是废纸。** `python tools/verify_bullet_vendor.py`：rc=0，
   `patches : 1 registered` + 那条理由，`VERDICT : 1 registered patch(es); every other file byte for byte identical`，
   `[OK] reference source … (sha256 99276578…)`。把补丁表里的 sha256 末位改一个字符（`…b1a0` → `…b1a1`）：
   rc=1，红的是 `! PATCHED … sha256 is not …`；把那个文件换回上游字节（表不动）：又多一条
   `! STALE … registered as patched but its bytes still equal the tarball`（"表里登记了却与上游相同"同样算失败）；
   两次都恢复后 rc=0。`tests/test_02_vendor_verify.py` 一个字节没改。
5. **产品 warning 清零，没有新增静音。** 同一棵树修之前的基线（全目标）：`src/` **88 行 / 71 处**
   （`-Wdeprecated-declarations` 68 处、`-Wformat-truncation` 1、`-Wformat` 1、`-Wswitch` 1），
   `third_party` 9 行 / 7 处。修之后：`src/` **0 行 / 0 处**，`third_party` 仍是 9 行 / 7 处。
   （判定阶段量的 `mmdm_report` 闭包那 16 行 / 10 处同在这 88/71 里，修完也一起归零。）
   `grep -rn "_CRT_SECURE_NO_WARNINGS\|-Wno-\|pragma warning(disable" src/ third_party/ cmake/ CMakeLists.txt`：
   `src/` 里 0 条；`-Wno-*` 全仓只有 `third_party/bullet-2.76/CMakeLists.txt` 那一条（第 3 格）；
   `_CRT_SECURE_NO_WARNINGS` 只有 bullet276 早就有的那条 target 级选项；`pragma warning(disable` 只在
   vendored 的 bullet/imath 里（上游原样，没动）。
6. **行为没变。** `mise run test --pattern 'test_05_physics|test_02_vendor_verify|test_03' -j 14`：
   cases=16 passed=16 failed=0（`test_02_vendor_verify` 4 条、`test_05_physics` 12 条）。
   注意 `test_03` 这一段按 runner 的规矩补成 `test_03.py`，匹配不到任何模块，所以受影响的那几块另点名跑了一遍：
   `mise run test --pattern 'test_03*|test_05_portable_data|test_05_profile' -j 14 --no-build`：
   cases=42 passed=37 failed=0 skipped=5 —— 5 条 skip 全是 `test_03_qt_whitelist` 的"便携产物不在
   `build/portable-build`"（与这次改动无关，跳过的理由里自带取回命令）。
   运行身份：`@7594dc3f`、branch `clang-03-vendored-compat`、`build/mmdm.exe`
   sha256 `465bea0414331218712f71305dac266b2bb2ff13f4a69355c6254e777de97b3d`（= `cl` 构建）。

**边界**：`cmake/`、`mise.toml`、`mise-tasks/`、`tests/`、`tools/` 里除 `verify_bullet_vendor.py` 之外
一个字没动；`third_party` 只动了上面那一个 TU 与 bullet 自己的 `CMakeLists.txt`。非 Windows 分支的
`std::getenv` / `std::fopen` / `std::strerror` 留在原处（那里不是弃用声明），编译选项也没有为其它平台加分支。
