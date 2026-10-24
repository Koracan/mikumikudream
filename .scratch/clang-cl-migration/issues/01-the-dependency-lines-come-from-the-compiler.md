# 01 依赖行只由编译器给，本仓不再改写

**要建的**：`clang-cl` 编一份源码时，交给 ninja 的依赖行走 `/showIncludes` 通道 ——
生成的构建规则里 `deps = msvc`、命令行里有 `/showIncludes`、没有 depfile 那一行、
也没有 `-clang:-MD` 系列。于是缓存跨树命中时回放出来的依赖行在两棵树里字面相同，
本仓不需要任何改写。这里只换通道，**不换编译器**：`cl` 走的就是这条通道，所以这一步在
今天的编译器上也是同一份规则。

注入落在一个新的构建描述片段 + CMake 的 `CMAKE_PROJECT_INCLUDE` 钩子；同一片段里必须有
configure 期的断言：格式是 msvc 且 flags 含 showIncludes，否则 `FATAL_ERROR`。

**Blocked by:** 无（可以立刻开始）

**Status:** done（分支 clang-01-dep-channel；读数见 Comments）

- [x] 真构建（缓存关）生成的规则里，每个编译规则都是 `deps = msvc` + `/showIncludes`，`-clang:-MD/-MT/-MF` 残留 0 条。
- [x] 新工作树构建后 `ninja -t deps` 里落在本树之外的仓库路径 0 条；第二次构建打印 `ninja: no work to do.`。
- [x] 把那 6 行注入临时指向一个空脚本，configure 以点名的 `FATAL_ERROR` 失败（不是构建成功而缓存归零）。
- [x] `mise run build` 在今天的 `cl` 上仍然绿，且 `ccache` 的 `Cacheable` 读数与改动前同量级。
- [x] 改一个被引用的头文件，相关的那条边重建（依赖表不是空的）。

## Comments

**落地**（分支 `clang-01-dep-channel`，基于 `34e51788`）

- `CMakeLists.txt`：`project()` 之前一行普通 `set(CMAKE_PROJECT_INCLUDE …/cmake/mmdm_dep_channel.cmake)`；
  `project()` 之后一行 `include(…/cmake/mmdm_dep_channel_guard.cmake)`。
- `cmake/mmdm_dep_channel.cmake`：给每个已启用的语言（C、CXX）注入
  `CMAKE_<lang>_DEPFILE_FORMAT=msvc` 与 `CMAKE_DEPFILE_FLAGS_<lang>=/showIncludes`。注入前先确认这个 CMake
  在 `project()` 之后仍然定义了 `CMAKE_DEPFILE_FLAGS_<lang>`（两个变量没有文档，名字被改掉时这条先响，
  断言因此不是同义反复），注入后断言格式是 msvc、flags 含 `/showIncludes`，否则 `FATAL_ERROR`；末尾留下
  `MMDM_DEP_CHANNEL_INJECTED`。
- `cmake/mmdm_dep_channel_guard.cmake`：`project()` 之后无条件跑，只查"那一段真的跑过"这**一件事实**。
  为什么非要它：`cl` 的平台模块本来就把这两个变量设成 msvc 与 `/showIncludes`，所以"钩子被指到空文件"与
  "钩子正常"的构建产物一模一样，只看变量值分辨不出来；下一格判的正是这件事。

**读数**（本机 14 逻辑核，全部 `CMAKE_BUILD_PARALLEL_LEVEL=7`；`CCACHE_DIR=C:\Users\korac\AppData\Local\mikumikudream\ccache`）

1. `mise run build` 绿（rc=0，`[OK] …\build\mmdm.exe`）。`build/CMakeFiles/rules.ninja`：30 条编译规则
   （29 CXX + 1 C），`deps = msvc` 30 条、编译命令行含 `/showIncludes` 30 条、`depfile = ` 0 条、
   `-clang:-MD/-MT/-MF` 0 条。缓存关那一份（`mise run portable-build` 的 configure 本来就不挂启动器）：
   `build/portable-build/CMakeFiles/rules.ninja` 同样 30/30/0/0，命令行前没有启动器前缀。
   与改动前的 `rules.ninja` 逐条比对：65 个 rule 块里 63 个字节相同（含全部 30 条编译规则与全部链接/归档规则），
   只有 `CLEAN` 与 `HELP` 不同 —— 它们嵌的是 `CMAKE_MAKE_PROGRAM` 的拼法（缓存里是 8.3 短路径），与依赖通道无关。
2. `ninja -C build -t deps`：47329 条依赖行。按每条边自己的目录解析成绝对路径后——本树 12928 条（缺 0 条）、
   主检出 `.dsh` 下的 Qt（7051 条，不是仓库路径）、落在这个工作树之外的主检出仓库路径 **0 条**、其余 27350 条是
   SDK/工具链（其中 26140 条是别的树在别的盘上录下、同时被 ninja 拉成相对拼法的 SDK 路径，在本机的任何目录下
   都还原不出来；它们不是仓库路径，而且编译规则与改动前字节相同 ⇒ 这些依赖行本身没变）。
   紧接着第二次 `mise run build`：rc=0，`ninja: no work to do.`
3. 把 `CMAKE_PROJECT_INCLUDE` 临时指向空文件 `build/empty_hook.cmake`：新构建目录（`build-hookprobe`）里
   configure 失败，`rc=2`（构建入口的 configure 失败码；cmake 自己 rc=1）：
   `CMake Error at cmake/mmdm_dep_channel_guard.cmake:6 (message): dependency channel: cmake/mmdm_dep_channel.cmake did not run through CMAKE_PROJECT_INCLUDE (…); the compile rule would silently fall back to depfiles`。
   已有 build 目录那一路也红：`cmake --build` 触发 RERUN_CMAKE，`rc=3`，同一条点名的 FATAL_ERROR。
   不是"构建成功而缓存归零"。随后删掉空文件、恢复那行 `set()`，再构建绿。
4. 在 `src/core/flag_scope.h` 末尾加一行注释 → 下一次构建重建 9 个 TU（`9 requests: 2 hit / 7 miss`），
   第一条就是 `mmdm_core.dir/flag_scope.cpp.obj`，另有 physics / report / eval / bake 等 8 条消费这个头的边；
   依赖表不是空的。恢复该头文件后再构建：`9 requests: 9 hit / 0 miss`（命中回放），构建绿。
5. `ccache` 读数：两次都是"空构建目录 + 同一份暖缓存"的一次全量，比的是构建自己打的那一行 ——
   改动前（`build/`，基线）`465 requests: 464 hit / 1 miss (99.8%)`；改动后（`build-compare/`）
   `465 requests: 464 hit / 1 miss (99.8%)`，五个数字逐个相同。（ccache 4.14 的 `--print-stats` 已经没有
   `Cacheable` 那一格：现在只有 `cache_miss` / `direct_cache_hit` / `preprocessed_cache_hit` /
   `unsupported_compiler_option`，那一行 requests/hit/miss 就是它的三个数的组合。）
6. `mise run portable-build`（`MMDM_PORTABLE_BUILD=ON`，`MMDM_BUILD_DIR=build/portable-build`）：rc=0，
   `[OK] …\build\portable-build\mmdm.exe`；便携构建按既有决定不挂编译缓存（`compiler cache: off`），
   依赖通道与常规构建同一份规则（见第 1 格）。

**边界**：这一步不换编译器，`cl` 的 30 条编译规则与改动前字节相同。非 Windows 主机上
`CMAKE_DEPFILE_FLAGS_<lang>` 不由平台模块定义，那条新断言会当场停下并点名 —— 与规格的「不在射程内：非 Windows 平台」
一致；没有为它加平台分支。
