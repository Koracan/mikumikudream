# 构建：编译缓存跨树共享，工具链当场解析

构建入口接一层按内容的编译缓存，编译器与其余工具同由 mise 装，编译器环境每次 configure 当场解析而不是捕捉一份快照，依赖行由编译器自己给。

**决定**

- 缓存就是 ccache 本体，接在 configure 的 `CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 上，按「预处理后的源码 + 编译参数」做内容哈希；开关一格（`MMDM_COMPILER_CACHE` = `off` / `auto` / `ccache`，默认 `auto`），实现只有 `tools/compiler_cache.py` 一份，接线在 `mise-tasks/build.py`。命中率是读数，不是判据。
- 跨树命中靠两条成对成立：键里不带构建目录（`CCACHE_NOHASHDIR`），以及把树内的绝对路径先抹成相对 cwd（`CCACHE_BASEDIR`）——缺一条，两棵树的命令行字面就不一样。
- 便携构建不吃缓存（发布字节不该取决于谁先编过）；点名要缓存而工具不在盘上是具名拒绝，`auto` 缺工具只响亮跳过一次。
- 编译器与 ccache、python 同由 mise 装、从 PATH 上来（`mise.toml` 的 `[tools]`），构建不再捕捉一份 `.bat` 的环境快照；代价是 `link` / `rc` / `mt` / `dumpbin` 与 CRT 仍来自 VS，而升级 VS 不需要记得删任何缓存。
- 编译器环境每次 configure 当场解析（`tools/cmake_driver.py`：`vswhere` 给 MSVC 工具目录，一条注册表查询给 SDK 根），要的那几个工具路径缺一个就在 configure 之前点名失败；configure 与 build 各是一个普通子进程、退出码仍是两个，configure 在「缓存里已经齐了这次要传的每个 `-D`」时跳过。

依赖行走编译器自己的 `/showIncludes`，注入挂在顶层 `project()` 的末尾（`cmake/mmdm_dep_channel.cmake` 经 `CMAKE_PROJECT_INCLUDE`），并带一条 configure 期断言——唯一的风险形态是它静默退回 depfile 通道而构建不失败。已知边界：一门语言若在子目录自己的 `project()` 里第一次 enable，就没有钩子回来改它，所以顶层 `project()` 一起声明 C 与 CXX。

被否掉的替代：sccache（basedirs 住在服务端，谁先起那个服务是看不见的状态）；`CCACHE_IGNOREOPTIONS`（命中不产依赖，改一个头文件不重建）；把命中率做成门禁（一次机器上的缓存状态会判红一次改动）；把编译器环境缓存成一份可作废的快照（读错时构建照样开始）。
