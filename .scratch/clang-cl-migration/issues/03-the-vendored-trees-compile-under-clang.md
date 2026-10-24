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

**落地**（五个提交）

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
- `src: every env name keeps its own answer, like getenv did`（最后一条，与本文件同一次提交）：复核发现
  accessor 的别名契约写错了（见文末"补一次回归"），改成"每个名字各占自己那条答案"；顺带三处小修：
  两个热路径的红臂开关改成与第三个同形的 `static const bool`、bullet 注释里的 20 改 19、
  `motion_edit.cpp` 的 `needed < 0` 兜底。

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
   sha256 `465bea0414331218712f71305dac266b2bb2ff13f4a69355c6254e777de97b3d`（= 这一轮之前的 `cl` 构建；
   文末那次修完回归之后的最终二进制是 `60f32652…`，读数见那一节）。

**补一次回归与三处小修（复核）**

`src/core/env.h` 的第一版只保**一个** `thread_local std::string`，于是"拿到 A 的指针、再问一次 B、
然后才用 A 的指针"读到的是 B 的值。`src/runtime/data_dirs.cpp` 的 `resolve_data_dirs()` 正是这个形状：
`explicit_root_env` 拿到 `MMDM_DATA_DIR`，下一句读 `MMDM_DATA_MODE` 把 storage 覆写，第三句才把
`explicit_root_env` 转成 string。只有"两个变量都给"这一格会错，所以逐处看 `getenv` 的替换是看不出来的。

修复前的实测（本树的 `build/mmdm.exe`）：

    $ MMDM_DATA_DIR='D:\tmp\datadir-probe' MMDM_DATA_MODE=user ./build/mmdm.exe --data-dir
    [INFO] data mode: explicit
    [INFO] data root: user                      <- 错
    主检出 main 的 build/mmdm.exe，同一串环境：
    [INFO] data mode: explicit
    [INFO] data root: D:\tmp\datadir-probe

**accessor 的最终形态**：`thread_local std::map<std::string, std::string>`（名字 → 它自己那条答案），
每次调用都重新 `_dupenv_s` 一次（环境在运行期改了也看得见），返回那条 string 的 `c_str()`。
`std::map` 是节点式的：插入新名字不会搬动旧名字的字符串，所以"读了 A、再读 B、然后用 A"是安全的；
**同一个名字**再读一次会让它自己那条指针失效 —— 这正是 `getenv` 的契约，也是唯一允许的失效。
"没设置交 nullptr、设置成空串交空串"两条不变。

`src/runtime/data_dirs.cpp` 那两处**保持**"先各存一份指针、再转 `std::string`"的形状，不回到原来
"一行里读两次"的写法：那种写法只有在 accessor 保证跨名字稳定时才成立，而这次的回归恰恰死在
"依赖这个保证"上；多写一行的版本对 accessor 的实现没有任何要求，下一回再动 accessor 也弄不坏它。
（accessor 修好之后那两行直读也能过，选前者是为了抗下一次改动。）

**三处小修**

- `src/physics/bullet_physics_stepper_internal.h`：`no_ground_red_arm()` 与 `no_pose_seed_red_arm()`
  改成与 `no_writeback_gate_red_arm()` 同形的 `static const bool`。这两个是每个物理步、每个实例都调的
  （`bullet_physics_stepper_assembly.cpp` 的预滚循环、`bullet_physics_stepper_preroll.cpp`），换到
  `mmdm::environment` 之后每次调用都是 `_dupenv_s` + 一次 string 赋值，不值得在 bench 盯的那条路上付。
  对现有判据没有影响：三个都是红色注入开关，判据都是**另起进程**设好环境再跑（`test_77_implicit_ground`
  用 `MMDM_PHYSICS_NO_GROUND`、`test_05_physics` 的 nonfinite-gate 用 `MMDM_PHYSICS_NO_WRITEBACK_GATE`），
  进程内没有任何地方 `putenv` / `SetEnvironmentVariable` 改它们；第三个本来就是"每进程一次"，跑的是同一批判据。
  `data_dirs.cpp`、`app_session.cpp` 这类"每次调用读一次"的普通开关保持原样。
- `third_party/bullet-2.76/CMakeLists.txt` 的注释：20 条 → **19 条**（实测：不加选项 rc=1、19 条
  `-Wc++11-narrowing`；加了 rc=0、0 error、0 warning）。
- `src/eval/motion_edit.cpp`：`std::snprintf(nullptr, 0, …)` 的返回值先判 `needed < 0`，真出错时返回
  "不带宽窄保证的那半句"（`… but its norm is not 1`，不带数字），不再走
  `static_cast<std::size_t>(-1) + 1` 那条巨量分配。这是不可达路径（`%.9g` 格式化一个 double 不会失败），
  但兜底不能是新的退化路径。

**修完之后的读数**（最终二进制 `build/mmdm.exe` sha256
`60f32652fff9bf05a414aae9d9a6fe37490025df4110d45581064f1307d54f70`，= `cl` 构建）

1. 三条命令行（`test_05_portable_data` 判的就是这条语义，所以这是行为面自证，不是新判据）：

       $ MMDM_DATA_DIR='D:\tmp\datadir-probe' MMDM_DATA_MODE=user ./build/mmdm.exe --data-dir
       [INFO] data mode: explicit
       [INFO] data root: D:\tmp\datadir-probe
       $ MMDM_DATA_MODE=user ./build/mmdm.exe --data-dir
       [INFO] data mode: user
       [INFO] data root: C:\Users\korac\AppData\Local/MikuMikuDream
       $ MMDM_DATA_DIR='D:\tmp\datadir-probe' ./build/mmdm.exe --data-dir
       [INFO] data mode: explicit
       [INFO] data root: D:\tmp\datadir-probe

2. `python tools/verify_bullet_vendor.py`：rc=0，`patches : 1 registered`，
   `VERDICT : 1 registered patch(es); every other file byte for byte identical`。
3. `mise run test --pattern 'test_05_physics|test_02_vendor_verify' -j 14 --no-build`：16/16 绿；
   `--pattern 'test_03*|test_05_portable_data|test_05_profile'`：42 cases / 37 passed / 0 failed / 5 skipped
   （仍是 `test_03_qt_whitelist` 的那 5 条便携产物 skip）；`--pattern 'test_77_implicit_ground'`：3/3 绿
   （`MMDM_PHYSICS_NO_GROUND` 那条红臂）。
4. 干净目录重建 clang-cl（`.dsh/build-clang` 删掉重来，缓存关）：rc=0，**error 0**，
   `src/` warning **0 行 / 0 处**，`third_party` 9 行 / 7 处（nanoem，未动）。
5. 65 个调用点复核：全部把答案存进一个 `const char *` 局部变量（没有一处内联使用）；除了
   `data_dirs.cpp` 那处，没有"跨一次 `environment()` 还用旧指针"的形状。accessor 换成 per-name 之后
   跨名字本来就安全，剩下的只有"同一个名字再读"这一种失效 —— 与 `getenv` 相同，而且值也不会变。

**边界**：`cmake/`、`mise.toml`、`mise-tasks/`、`tests/`、`tools/` 里除 `verify_bullet_vendor.py` 之外
一个字没动；`third_party` 只动了上面那一个 TU 与 bullet 自己的 `CMakeLists.txt`。非 Windows 分支的
`std::getenv` / `std::fopen` / `std::strerror` 留在原处（那里不是弃用声明），编译选项也没有为其它平台加分支。
